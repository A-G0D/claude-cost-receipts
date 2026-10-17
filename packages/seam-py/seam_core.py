"""seam_core — Python port of @seam/core (PROTOCOL.md v0.1): NDJSON decode, envelope, ULID. Stdlib only.
Event log is not ported yet (use the TS reference); shortcut: port when a Python project needs resumable logs."""
import codecs, json, os, re, time

_B32 = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
_last = [-1, 0]
TRACE_RE = re.compile(r"^00-[0-9a-f]{32}-[0-9a-f]{16}-[0-9a-f]{2}$")
ID_RE = re.compile(r"^[0-9A-HJKMNP-TV-Z]{26}$")


def ulid(now_ms=None):
    now = int(time.time() * 1000) if now_ms is None else now_ms
    if not isinstance(now, int) or now < 0:
        raise ValueError("seam: ulid time must be a non-negative integer")
    r = int.from_bytes(os.urandom(10), "big")
    if now == _last[0]:
        r = (_last[1] + 1) & ((1 << 80) - 1)
    _last[:] = [now, r]
    n = (now << 80) | r
    return "".join(_B32[(n >> (5 * i)) & 31] for i in range(25, -1, -1))


def traceparent():
    return f"00-{os.urandom(16).hex()}-{os.urandom(8).hex()}-01"


def envelope(msg, trace=None, cap=None, seq=None):
    seam = {"id": ulid(), "trace": trace or traceparent()}
    if cap:
        seam["cap"] = cap
    if seq is not None:
        seam["seq"] = seq
    seam.update(msg.get("_meta", {}).get("seam", {}))  # existing fields win: forwarding keeps trace
    return {**msg, "_meta": {**msg.get("_meta", {}), "seam": seam}}


def check_envelope(msg):
    s = (msg.get("_meta") or {}).get("seam") or {}
    if not ID_RE.match(str(s.get("id", ""))):
        raise ValueError("seam: bad or missing _meta.seam.id")
    if not TRACE_RE.match(str(s.get("trace", ""))):
        raise ValueError("seam: bad or missing _meta.seam.trace")
    return s


def encode(msg):
    return json.dumps(msg, ensure_ascii=False, separators=(",", ":")) + "\n"


class Decoder:
    def __init__(self, max_line=8 << 20):
        self.buf, self.max_line, self.sd = "", max_line, codecs.getincrementaldecoder("utf-8")()

    def feed(self, chunk):
        self.buf += chunk if isinstance(chunk, str) else self.sd.decode(chunk)
        *lines, self.buf = self.buf.split("\n")
        out = []
        try:
            for l in lines + [self.buf]:
                if len(l) > self.max_line:
                    raise ValueError("seam: line exceeds max_line")
                if l is self.buf:
                    break
                if not l.strip():
                    continue
                m = json.loads(l)
                if not isinstance(m, dict):
                    raise ValueError("seam: message must be a JSON object")
                out.append(m)
        except Exception as e:
            e.messages = out
            raise
        return out
