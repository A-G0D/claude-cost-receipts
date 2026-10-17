import pathlib, pytest
from seam_core import Decoder, check_envelope, encode, envelope, ulid

FIX = pathlib.Path(__file__).resolve().parents[2] / "conformance" / "events.ndjson"


def test_conformance_fixture_bytewise_chunks():
    d, out = Decoder(), []
    for b in FIX.read_bytes():
        out += d.feed(bytes([b]))
    assert len(out) == 2 and all(check_envelope(m) for m in out)
    assert out[1]["result"]["ok"] == "é€😀 line\nbreak"
    assert "".join(encode(m) for m in out) == FIX.read_text()  # byte-identical re-encode = cross-language contract


def test_ulid_monotonic_and_validated():
    ids = [ulid(1700000000000) for _ in range(500)]
    assert ids == sorted(ids) and len(set(ids)) == 500
    with pytest.raises(ValueError):
        ulid(-1)


def test_envelope_forwarding_and_errors():
    m = envelope({"jsonrpc": "2.0", "method": "x"})
    check_envelope(m)
    assert envelope(m)["_meta"]["seam"]["trace"] == m["_meta"]["seam"]["trace"]
    with pytest.raises(ValueError):
        check_envelope({"_meta": {"seam": {"id": "x"}}})
    with pytest.raises(ValueError) as e:
        Decoder().feed('{"a":1}\n[1]\n')
    assert e.value.messages == [{"a": 1}]
