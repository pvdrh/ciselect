"""Golden OTel D1 (tiêu chí 7): 353 mutant × 4 mode luật, không cần git. Thêm 31 ca tổng hợp × 4 mode."""
import json
from pathlib import Path

import pytest

from ciselect.compose_owner import owner_by_line
from ciselect.config import load
from ciselect.diff import parse
from ciselect.graph import extract_edges
from ciselect.rules import Decision, reach
from ciselect.scope import is_doc, scope

ROOT = Path(__file__).parents[1]
G = Path(__file__).parent / "golden" / "otel-d1"
S = Path(__file__).parent / "golden" / "otel-synth"
EXP = [json.loads(x) for x in open(G / "expected.jsonl", encoding="utf-8")]
SYN = [json.loads(x) for x in open(S / "cases.jsonl", encoding="utf-8")]
CFG = load((ROOT / "examples" / "otel-demo" / ".ciselect.yml").read_text(encoding="utf-8"))
CAT = json.loads((G / "catalog.json").read_text(encoding="utf-8"))
OWNER = owner_by_line((G / "compose.yaml").read_text(encoding="utf-8"))
EDGES = extract_edges(G / "compose.yaml", G / ".env")["env"]


def _touch(t, svcs):  # meta_of + touches của luận văn, viết lại gọn cho golden bản nguyên văn
    mod, _, rest = t.partition("::")
    if mod == "test_collector":
        return True
    p = rest[rest.find("[") + 1:-1] if "[" in rest else ""
    return bool(svcs & (set(p.split("->")) if mod == "test_traces_edges" else {p}))


def _decide(ch, mode):
    from ciselect.comments import comment_only
    sc = scope(ch, CFG, OWNER)
    tests, s = CAT["tests"], sc.service
    if sc.reason == "docs_only":
        d = Decision(set(), False, set())
    elif not sc.in_scope:
        d = Decision(set(CAT["services"]), True, set(tests))
    elif mode == "b0p":
        d = Decision({s}, True, set(tests))
    elif mode == "b1h" and comment_only([c for c in ch if not is_doc(c.path, CFG)]):
        d = Decision({s}, False, set())
    else:
        svcs = {s} | (reach(EDGES, s, 1, "undirected") if mode == "b2" else set())
        t = {x for x in tests if _touch(x, svcs)}
        d = Decision({s}, bool(t), t)
    return {"mode": mode, "in_scope": sc.in_scope, "service": s, "reason": sc.reason,
            "build": sorted(d.build), "e2e": d.e2e, "tests": sorted(d.tests)}


def golden_case(mid, mode):
    return _decide(parse((G / "patches" / f"{mid}.patch").read_text(encoding="utf-8")), mode)


@pytest.mark.parametrize("row", EXP, ids=lambda r: f"{r['case']}-{r['mode']}")
def test_golden_otel(row):
    assert golden_case(row["case"], row["mode"]) == row["out"]


@pytest.mark.parametrize("row", SYN, ids=lambda r: f"{r['case']}-{r['mode']}")
def test_golden_otel_synth(row):
    ch = parse((S / row["diff"]).read_text(encoding="utf-8"))
    assert _decide(ch, row["mode"]) == row["out"]
