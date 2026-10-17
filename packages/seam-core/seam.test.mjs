import { test } from 'node:test';
import assert from 'node:assert/strict';
import { mkdtempSync, appendFileSync, readdirSync, statSync, utimesSync, writeFileSync } from 'node:fs';
import { createHash } from 'node:crypto';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { ulid, envelope, checkEnvelope, Decoder, encode, EventLog, TRACE_RE, Cas } from './seam.mjs';

test('ulid: 26 chars, time-sortable', () => {
  const a = ulid(1000), b = ulid(2000);
  assert.match(a, /^[0-9A-HJKMNP-TV-Z]{26}$/); assert.ok(a < b);
});
test('envelope adds id+trace, preserves forwarded trace', () => {
  const m = envelope({ jsonrpc: '2.0', method: 'x' });
  checkEnvelope(m); assert.match(m._meta.seam.trace, TRACE_RE);
  assert.equal(envelope(m)._meta.seam.trace, m._meta.seam.trace);
  assert.throws(() => checkEnvelope({ _meta: { seam: { id: 'x' } } }));
});
test('decoder: partial + multiple lines, embedded newline in string', () => {
  const d = new Decoder(), l = encode({ a: 'x\ny' }) + encode({ b: 2 });
  assert.deepEqual(d.feed(l.slice(0, 5)), []);
  assert.deepEqual(d.feed(l.slice(5)), [{ a: 'x\ny' }, { b: 2 }]);
  assert.throws(() => new Decoder().feed('{bad\n'));
  assert.throws(() => new Decoder(10).feed('x'.repeat(50)));
});
test('event log: seq, resume, tail without gap/dup, torn-line recovery', () => {
  const p = join(mkdtempSync(join(tmpdir(), 'seam-')), 't.ndjson');
  let log = new EventLog(p);
  for (let i = 0; i < 3; i++) log.append({ n: i });
  const got = []; const un = log.subscribe(2, (e) => got.push(e.seq));
  log.append({ n: 3 }); un(); log.append({ n: 4 });
  assert.deepEqual(got, [2, 3, 4]); // 2,3 replayed, 4 live
  appendFileSync(p, '{"seq":6,"tru'); // crash mid-write
  log = new EventLog(p);
  assert.equal(log.append({ n: 'after' }).seq, 6); // torn line dropped; seq resumes at last good + 1
  assert.deepEqual(log.replay(5).map((e) => e.seq), [5, 6]);
});

test('ulid: monotonic in same ms, rejects bad time', () => {
  const ids = Array.from({ length: 500 }, () => ulid(1700000000000));
  assert.deepEqual(ids, [...ids].sort()); assert.equal(new Set(ids).size, 500);
  assert.throws(() => ulid(NaN)); assert.throws(() => ulid(-1));
});
test('decoder: multibyte split across Buffer chunks; non-object rejected; good msgs kept on error', () => {
  const b = Buffer.from(encode({ a: 'é€😀' })), d = new Decoder(), out = [];
  for (const byte of b) out.push(...d.feed(Buffer.from([byte])));
  assert.deepEqual(out, [{ a: 'é€😀' }]);
  assert.throws(() => new Decoder().feed('[1]\n'));
  try { new Decoder().feed('{"a":1}\n{bad\n'); assert.fail(); } catch (e) { assert.deepEqual(e.messages, [{ a: 1 }]); }
  assert.throws(() => new Decoder(10).feed('{"k":"' + 'x'.repeat(50) + '"}\n'));
});
test('event log: bad payload no gap, throwing/re-entrant subscribers, corrupt middle, bad from', () => {
  const p = join(mkdtempSync(join(tmpdir(), 'seam-')), 't.ndjson'), log = new EventLog(p);
  assert.throws(() => log.append({ x: 1n })); assert.equal(log.append({}).seq, 1);
  log.subscribe(2, () => { throw new Error('x'); }); // poison: dropped on first live event
  log.append({}); assert.equal(log.append({}).seq, 3);
  const seen = []; let once = true;
  log.subscribe(1, (e) => { seen.push(e.seq); if (once) { once = false; log.append({ re: 1 }); } });
  log.append({}); assert.deepEqual(seen, [1, 2, 3, 4, 5]);
  assert.throws(() => log.subscribe(undefined, () => {}));
  appendFileSync(p, '{"x":1}\n{"seq":99}\n'); // seq-less + gapped lines
  const l2 = new EventLog(p); assert.equal(l2.seq, 5); assert.equal(l2.append({}).seq, 6);
});
test('conformance fixture: bytewise decode, valid envelopes, byte-identical re-encode', async () => {
  const { readFileSync } = await import('node:fs');
  const raw = readFileSync(new URL('../../conformance/events.ndjson', import.meta.url)), d = new Decoder(), out = [];
  for (const b of raw) out.push(...d.feed(Buffer.from([b])));
  assert.equal(out.length, 2); out.forEach(checkEnvelope);
  assert.equal(out.map(encode).join(''), raw.toString('utf8'));
});
test('cas: roundtrip, sha256 artifact, bytes, preview', () => {
  const cas = new Cas(mkdtempSync(join(tmpdir(), 'cas-'))), s = 'héllo €😀 '.repeat(40);
  const r = cas.put(s);
  assert.equal(r.artifact, 'sha256:' + createHash('sha256').update(s, 'utf8').digest('hex'));
  assert.equal(r.bytes, Buffer.byteLength(s)); assert.equal(r.preview, s.slice(0, 200));
  assert.equal(cas.read(r.artifact).toString('utf8'), s);
  const b = cas.put(Buffer.from([0, 1, 2])); assert.deepEqual(cas.read(b.artifact), Buffer.from([0, 1, 2]));
});
test('cas: idempotent put, 0600 mode, single blob', () => {
  const dir = mkdtempSync(join(tmpdir(), 'cas-')), cas = new Cas(dir);
  const a = cas.put('same'), b = cas.put('same');
  assert.deepEqual(a, b);
  assert.deepEqual(readdirSync(dir), [a.artifact.slice(7)]);
  assert.equal(statSync(join(dir, a.artifact.slice(7))).mode & 0o777, 0o600);
});
test('cas: range read clamps at EOF', () => {
  const cas = new Cas(mkdtempSync(join(tmpdir(), 'cas-'))), { artifact } = cas.put('0123456789');
  assert.equal(cas.read(artifact, 2, 3).toString(), '234');
  assert.equal(cas.read(artifact, 8).toString(), '89');
  assert.equal(cas.read(artifact, 50).length, 0);
  assert.equal(cas.read(artifact).toString(), '0123456789');
  assert.throws(() => cas.read(artifact, -1));
});
test('cas: traversal and malformed hashes rejected, missing throws', () => {
  const cas = new Cas(mkdtempSync(join(tmpdir(), 'cas-')));
  for (const bad of ['../../etc/passwd', 'sha256:../../x', 'sha256:' + 'A'.repeat(64), 'sha256:' + 'a'.repeat(63), 'md5:' + 'a'.repeat(64), '', undefined]) {
    assert.throws(() => cas.read(bad), TypeError); assert.throws(() => cas.ref(bad), TypeError);
  }
  assert.throws(() => cas.read('sha256:' + 'a'.repeat(64)));
  assert.throws(() => cas.ref('sha256:' + 'a'.repeat(64)));
});
test('cas: gc keeps referenced blobs, deletes unreferenced old ones', () => {
  const dir = mkdtempSync(join(tmpdir(), 'cas-')), cas = new Cas(dir);
  const old = (h) => utimesSync(join(dir, h.slice(7)), new Date(Date.now() - 3600e3), new Date(Date.now() - 3600e3));
  const keep = cas.put('keep me'), drop = cas.put('drop me'), fresh = cas.put('fresh');
  [keep, drop].forEach((r) => old(r.artifact));
  cas.ref(keep.artifact); cas.ref(keep.artifact); cas.unref(keep.artifact);
  assert.equal(cas.gc({ maxAgeMs: 1000 }), 1); // drop only: keep is referenced, fresh is too new
  assert.equal(cas.read(keep.artifact).toString(), 'keep me');
  assert.throws(() => cas.read(drop.artifact));
  assert.equal(cas.read(fresh.artifact).toString(), 'fresh');
  cas.unref(keep.artifact); old(keep.artifact);
  assert.equal(cas.gc({ maxAgeMs: 1000 }), 1); // refcount back to 0 -> collected
  assert.throws(() => cas.read(keep.artifact));
  assert.throws(() => cas.gc({ maxAgeMs: -1 }), RangeError);
});

test('cas: re-put refreshes mtime (gc keeps it) and repairs truncated blob', () => {
  const dir = mkdtempSync(join(tmpdir(), 'cas-')), c = new Cas(dir);
  const { artifact } = c.put('hello world'), p = join(dir, artifact.slice(7));
  const old = new Date(Date.now() - 1e7); utimesSync(p, old, old);
  c.put('hello world'); assert.equal(c.gc({ maxAgeMs: 1000 }), 0);
  writeFileSync(p, 'hel'); c.put('hello world');
  assert.equal(c.read(artifact).toString(), 'hello world');
});
