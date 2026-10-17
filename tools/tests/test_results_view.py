import sys, os, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import results_view as r
d = tempfile.mkdtemp()
def w(n, s): p = os.path.join(d, n); open(p, "w").write(s); return p
a = w("a.log", '{"id":"1","ok":true}\n{"id":"2","ok":false}\nn=2 DONE\n{bad\n')
b = w("b.log", '{"id":"2","ok":true}\n{"id":"3","ok":false}\n')
A, B = r.load(a)[0], r.load(b)[0]
assert A == {"1": True, "2": False} and B == {"2": True, "3": False}, (A, B)
# ok must be a real bool; dup ids keep first and are reported
x, note = r.load(w("x.log", '{"id":"1","ok":"false"}\n{"id":"2","ok":null}\n{"id":"3","ok":true}\n{"id":"3","ok":false}\n'))
assert x == {"3": True} and "1 dup" in note and "self-check" in note, (x, note)
# cd mode: missing/NaN/bool cd = FAIL (kept in n), ignores ok
c = w("c.log", '{"id":"1","ok":true,"cd":0.2}\n{"id":"2","ok":false,"cd":0.01}\n{"id":"3","ok":false}\n{"id":"4","cd":NaN}\n{"id":"5","cd":true}\n')
assert r.load(c, 0.05)[0] == {"1": False, "2": True, "3": False, "4": False, "5": False}
# json {id: cd}: bool/NaN/str are fails, not inverted passes; non-dict tolerated
j = w("p.json", '{"1": 0.01, "2": 5.2, "3": "x", "4": true, "5": false, "6": NaN}')
assert r.load(j)[0] == {"1": True, "2": False, "3": False, "4": False, "5": False, "6": False}
assert r.load(j, 0.005)[0]["1"] is False and "cd < 0.05" in r.load(j)[1]
assert r.load(w("l.json", "[1]"))[0] == {}
lo, hi = r.wilson(5, 10); assert 0.23 < lo < 0.24 and 0.76 < hi < 0.77, (lo, hi)
assert r.wilson(0, 0) == (0.0, 0.0)
assert r.binom_p(0, 0) == 1.0 and abs(r.binom_p(2, 127) - 0) < 1e-30 and r.binom_p(5, 5) == 1.0 and abs(r.binom_p(1, 7) - 0.0703125) < 1e-9
h = r.render({"a.log": A, "b.log": B})
assert "paired n=1: only this 1, only first 0, sign-test p=1" in h and h.count('class="p"') == 2 and 'class="f"' in h
assert "<i></i>" in h and 'role="img"' in h and "forced-colors" in h
assert "no result lines" in r.render({"e.log": {}}) and "Eval runs" in h
assert r.diff({"a": A, "b": B}) == [("b", "2", False, True)]
print("results_view ok")
