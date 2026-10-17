// @seam/core — PROTOCOL.md v0.1: NDJSON framing, _meta.seam envelope, resumable seq event log. Zero deps.
import { createHash, randomBytes } from 'node:crypto';
import { appendFileSync, closeSync, existsSync, fstatSync, mkdirSync, openSync, readdirSync, readFileSync, readSync, renameSync, rmSync, statSync, unlinkSync, utimesSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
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

const HASH_RE = /^sha256:([0-9a-f]{64})$/;
/** EXPERIMENTAL, not part of Seam v0.2 (E1 killed the dedupe case for exact subagent re-reads; main sessions/near-dups untested). Content-addressed blob store: blob = <dir>/<sha256 hex>, refcount = <hex>.ref sidecar. Single writer per dir (no lock). */
export class Cas {
  constructor(dir) { this.dir = dir; mkdirSync(dir, { recursive: true, mode: 0o700 }); }
  #hex(hash) { const m = typeof hash === 'string' && HASH_RE.exec(hash); if (!m) throw new TypeError('seam: bad artifact hash (want sha256:<64 lowercase hex>)'); return m[1]; }
  #path(hex) { return join(this.dir, hex); }
  #writeAtomic(path, data) { const tmp = `${path}.${randomBytes(6).toString('hex')}.tmp`; writeFileSync(tmp, data, { mode: 0o600 }); renameSync(tmp, path); }
  #refs(hex) { try { return Number(readFileSync(this.#path(hex) + '.ref', 'utf8')) || 0; } catch (e) { if (e.code === 'ENOENT') return 0; throw e; } }
  #existing(hash) { const hex = this.#hex(hash); if (!existsSync(this.#path(hex))) throw new Error(`seam: no such artifact ${hash}`); return hex; }
  /** Stores bytes (string = utf8). Idempotent: an existing blob is not rewritten. */
  put(input) {
    const buf = typeof input === 'string' ? Buffer.from(input, 'utf8') : Buffer.from(input);
    const hex = createHash('sha256').update(buf).digest('hex'), p = this.#path(hex);
    // size check catches truncated blobs; utimes keeps a re-put blob from being gc'd as stale
    if (!existsSync(p) || statSync(p).size !== buf.length) this.#writeAtomic(p, buf); else utimesSync(p, new Date(), new Date());
    // shortcut: preview decodes only the first 800 bytes, always >= 200 chars of utf8, upgrade if chars can exceed 4 bytes
    return { artifact: `sha256:${hex}`, bytes: buf.length, preview: buf.subarray(0, 800).toString('utf8').slice(0, 200) };
  }
  /** Returns up to `limit` bytes starting at `offset` (short or empty past EOF). Throws if missing. */
  read(hash, offset = 0, limit = 65536) {
    const hex = this.#hex(hash);
    if (!Number.isSafeInteger(offset) || offset < 0 || !Number.isSafeInteger(limit) || limit < 0) throw new RangeError('seam: offset/limit must be non-negative integers');
    const fd = openSync(this.#path(hex), 'r');
    try {
      const n = Math.max(0, Math.min(limit, fstatSync(fd).size - offset)), out = Buffer.alloc(n);
      return out.subarray(0, n ? readSync(fd, out, 0, n, offset) : 0);
    } finally { closeSync(fd); }
  }
  ref(hash) { const hex = this.#existing(hash); this.#writeAtomic(this.#path(hex) + '.ref', String(this.#refs(hex) + 1)); }
  unref(hash) { const hex = this.#existing(hash); this.#writeAtomic(this.#path(hex) + '.ref', String(Math.max(0, this.#refs(hex) - 1))); }
  /** Deletes blobs with refcount 0 whose mtime is older than maxAgeMs. Returns the deleted count. */
  gc({ maxAgeMs } = {}) {
    if (!Number.isFinite(maxAgeMs) || maxAgeMs < 0) throw new RangeError('seam: maxAgeMs must be a number >= 0');
    const cutoff = Date.now() - maxAgeMs; let deleted = 0;
    for (const name of readdirSync(this.dir)) {
      if (!/^[0-9a-f]{64}$/.test(name)) continue; // skips .ref sidecars and .tmp files
      const p = this.#path(name);
      if (this.#refs(name) > 0 || statSync(p).mtimeMs > cutoff) continue;
      unlinkSync(p); rmSync(p + '.ref', { force: true }); deleted++;
    }
    return deleted;
  }
}
