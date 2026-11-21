# tests/test_rules.py
from ciselect.config import load
from ciselect.diff import parse
from ciselect.rules import b0_out, decide, touching

CFG = load("""
version: 1
mode: b2
services: {web: src/web/, api: src/api/, db: src/db/}
tests: {list: [a, b, c], touches: {a: [web], b: [api]}}
graph: {edges: [[web, api], [api, db]]}
""")
T = ["a", "b", "c"]


def _ch(p, minus="x = 1", plus="x = 2"):
    return parse(f"diff --git a/{p} b/{p}\n--- a/{p}\n+++ b/{p}\n@@ -1 +1 @@\n-{minus}\n+{plus}\n")


def test_missing_touches_means_all():
    assert touching(T, CFG.touches, {"db"}) == {"c"}


def test_decide_modes():
    e = {("web", "api"), ("api", "db")}
    assert decide(_ch("src/db/q.py"), CFG, "b1", [], None, T)["tests"] == ["c"]
    assert decide(_ch("src/db/q.py"), CFG, "b2", [], e, T)["tests"] == ["b", "c"]
    assert decide(_ch("src/db/q.py"), CFG, "b0p", [], None, T)["tests"] == T
    assert decide(_ch("src/db/q.py", "x = 1  # a", "x = 1  # b"), CFG, "b1h", [], None, T)["e2e"] is False
    out = decide(_ch("Makefile"), CFG, "b1", [], None, T)
    assert out == {"mode": "b1", "in_scope": False, "service": None, "reason": "file_not_in_scope:Makefile",
                   "build": ["api", "db", "web"], "e2e": True, "tests": T}


def test_b0_out():
    assert b0_out(CFG, T, "b1", "config_new")["build"] == ["api", "db", "web"]
