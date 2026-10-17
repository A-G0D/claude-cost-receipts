import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import token_drift as t

A = ':root[data-theme="x"] { --a: rgb(0 0 0 / .90); --b: #FFF; --c: 1; }'
B = ':root[data-theme="x"] { --a: rgb(0 0 0 / .9); --b: #fff; --d: 2; }'


def test_normalises_and_diffs():
    miss, chg, extra = t.drift(t.block(A, "x"), t.block(B, "x"))
    assert (miss, chg, extra) == (["--c"], [], ["--d"])


def test_later_block_wins():
    css = ':root[data-theme="x"] { --a: 1; }\n:root[data-theme="x"] { --a: 2; }'
    assert t.block(css, "x") == {"--a": "2"}
