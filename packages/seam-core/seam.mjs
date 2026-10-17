// @seam/core — PROTOCOL.md v0.1: NDJSON framing, _meta.seam envelope, resumable seq event log. Zero deps.
import { randomBytes } from 'node:crypto';
import { appendFileSync, existsSync, readFileSync, renameSync, writeFileSync } from 'node:fs';
import { StringDecoder } from 'node:string_decoder';

const B32 = '0123456789ABCDEFGHJKMNPQRSTVWXYZ';
let lastT = -1, lastR = 0n;
/** Monotonic within a ms (ULID spec): same-ms calls increment the previous random part. */
export function ulid(now = Date.now()) {
  if (!Number.isSafeInteger(now) || now < 0) throw new RangeError('seam: ulid time must be a non-negative integer');
  let t = '', r = randomBytes(10);
  for (let i = 9; i >= 0; i--) { t = B32[now % 32] + t; now = Math.floor(now / 32); }
  let big = 0n; for (const b of r) big = (big << 8n) | BigInt(b);
  if (now === lastT) big = (lastR + 1n) & ((1n << 80n) - 1n); // shortcut: wraps on 2^80 same-ms calls, never in practice
  lastT = now; lastR = big;
  let s = ''; for (let i = 0; i < 16; i++) { s = B32[Number(big & 31n)] + s; big >>= 5n; }
  return t + s;
}
export const traceparent = () => `00-${randomBytes(16).toString('hex')}-${randomBytes(8).toString('hex')}-01`;
export const TRACE_RE = /^00-[0-9a-f]{32}-[0-9a-f]{16}-[0-9a-f]{2}$/;

/** Add the mandatory envelope. Existing _meta.seam fields win, so forwarding keeps the original trace. */
export function envelope(msg, { trace, cap, seq } = {}) {
  const seam = { id: ulid(), trace: trace ?? traceparent(), ...(cap && { cap }), ...(seq !== undefined && { seq }), ...msg._meta?.seam };
  return { ...msg, _meta: { ...msg._meta, seam } };
}
export function checkEnvelope(msg) {
  const s = msg?._meta?.seam;
  if (!s || typeof s.id !== 'string' || !/^[0-9A-HJKMNP-TV-Z]{26}$/.test(s.id)) throw new Error('seam: bad or missing _meta.seam.id');
  if (!TRACE_RE.test(s.trace ?? '')) throw new Error('seam: bad or missing _meta.seam.trace');
  return s;
}

export const encode = (msg) => JSON.stringify(msg) + '\n'; // JSON.stringify never emits a raw newline

/** Streaming NDJSON decoder: feed(chunk) -> array of messages; partial lines are buffered. */
export class Decoder {
  constructor(maxLine = 8 << 20) { this.buf = ''; this.maxLine = maxLine; this.sd = new StringDecoder('utf8'); }
  /** Throws on a malformed/non-object/oversized line (caller closes the connection); messages parsed before it are on err.messages. */
  feed(chunk) {
    this.buf += typeof chunk === 'string' ? chunk : this.sd.write(chunk);
    const out = [], lines = this.buf.split('\n');
    this.buf = lines.pop();
    try {
      for (const l of [...lines, this.buf]) {
        if (l.length > this.maxLine) throw new Error('seam: line exceeds maxLine'); // chars, not bytes
        if (l === this.buf) break;
        if (!l.trim()) continue;
        const m = JSON.parse(l);
        if (m === null || typeof m !== 'object' || Array.isArray(m)) throw new Error('seam: message must be a JSON object');
        out.push(m);
      }
    } catch (e) { e.messages = out; throw e; }
    return out;
  }
}

/** Append-only seq-numbered event log (one file per task). SINGLE WRITER per file (no lock: two instances duplicate seqs).
 *  Recovers seq on open; drops a torn/invalid tail (atomic rewrite). Sync I/O: fine for per-task logs, not for hot paths. */
export class EventLog {
  constructor(path) {
    this.path = path; this.subs = new Set(); this.seq = 0;
    if (existsSync(path)) {
      const lines = readFileSync(path, 'utf8').split('\n'), keep = [];
      for (const l of lines) {
        if (!l) continue;
        let q; try { q = JSON.parse(l)?.seq; } catch { break; }
        if (!Number.isSafeInteger(q) || q !== this.seq + 1) break; // seq-less or gapped line = corrupt tail
        this.seq = q; keep.push(l);
      }
      if (keep.length !== lines.filter(Boolean).length || !readFileSync(path, 'utf8').endsWith('\n')) {
        writeFileSync(path + '.tmp', keep.map((l) => l + '\n').join('')); renameSync(path + '.tmp', path);
      }
    } else writeFileSync(path, '');
  }
  append(event) {
    const e = { ...event, seq: this.seq + 1 };
    appendFileSync(this.path, encode(e)); // encode first: a bad payload throws before seq advances
    this.seq = e.seq;
    for (const cb of [...this.subs]) try { cb(e); } catch { this.subs.delete(cb); } // a throwing subscriber is dropped, never breaks the log
    return e;
  }
  replay(from = 1) { return readFileSync(this.path, 'utf8').split('\n').filter(Boolean).map((l) => JSON.parse(l)).filter((e) => e.seq >= from); }
  /** events/subscribe {from}: replay then tail, no gap or duplicate. Returns unsubscribe. */
  subscribe(from, cb) {
    if (!Number.isSafeInteger(from) || from < 1) throw new RangeError('seam: from must be an integer >= 1');
    let last = from - 1; const queue = [];
    const push = (e) => { if (e.seq > last) { last = e.seq; cb(e); } };
    const live = (e) => queue.push(e); // buffer live events during replay so re-entrant appends stay ordered
    this.subs.add(live);
    try { for (const e of this.replay(from)) push(e); } catch (err) { this.subs.delete(live); throw err; }
    this.subs.delete(live); this.subs.add(push);
    for (const e of queue) push(e);
    return () => this.subs.delete(push);
  }
}
