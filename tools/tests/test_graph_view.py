import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import graph_view as g
P = lambda i: {"id": i, "verified": True}
G = {"a": {"div": 0, "title": "A", "prereqs": [], "problems": [P("p1")]},
     "b": {"div": 1, "title": "B", "prereqs": ["a"], "problems": [P("p2")]},
     "c": {"div": 1, "title": "C", "prereqs": ["a"], "problems": []}}
st = g.status(G, {"p": {}})
assert st == {"a": "next", "b": "locked", "c": "info"}, st
S = {"p": {f"p1": {"solves": [{"rung": 0, "day": "d1"}]}}, "placed": ["a"]}
assert g.status(G, S)["a"] == "placed" and g.status(G, S)["b"] == "next"
assert 'data-id="b"' in g.render(G, {"p": {}})
print("graph_view ok")
