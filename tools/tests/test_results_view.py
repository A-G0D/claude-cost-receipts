import sys, os, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import results_view as r
d = tempfile.mkdtemp()
a, b = os.path.join(d, "a.log"), os.path.join(d, "b.log")
open(a, "w").write('{"id":"1","ok":true}\n{"id":"2","ok":false}\nn=2 DONE\n{bad\n')
open(b, "w").write('{"id":"2","ok":true}\n{"id":"3","ok":false}\n')
A, B = r.load(a), r.load(b)
assert A == {"1": True, "2": False} and B == {"2": True, "3": False}, (A, B)
c = os.path.join(d, "c.log"); open(c, "w").write('{"id":"1","ok":true,"cd":0.2}\n{"id":"2","ok":false,"cd":0.01}\n{"id":"3","ok":false}\n')
assert r.load(c, 0.05) == {"1": False, "2": True}  # cd mode ignores ok and rows without cd
j = os.path.join(d, "p.json"); open(j, "w").write('{"1": 0.01, "2": 5.2, "3": "x"}')
assert r.load(j) == {"1": True, "2": False} and r.load(j, 0.005) == {"1": False, "2": False}
lo, hi = r.wilson(5, 10); assert 0.23 < lo < 0.24 and 0.76 < hi < 0.77, (lo, hi)
assert r.wilson(0, 0) == (0.0, 0.0)
h = r.render({"a.log": A, "b.log": B})
assert "paired n=1: only this 1, only first 0" in h and h.count('class="p"') == 2 and 'class="f"' in h
assert "<i></i>" in h  # not-run cell
assert "no result lines" in r.render({"e.log": {}}) and "Eval runs" in h
print("results_view ok")
