"""Golden OpenTelemetry Demo, bộ mutant của luận văn: 353 mutant × 4 mode luật, không cần git. Thêm 31 ca tổng hợp × 4 mode."""
import json
from pathlib import Path

import pytest

from ciselect.compose_owner import owner_by_line
from ciselect.config import load
from ciselect.diff import parse
from ciselect.graph import extract_edges
from ciselect.rules import decide

ROOT = Path(__file__).parents[1]
G = Path(__file__).parent / "golden" / "otel-d1"
S = Path(__file__).parent / "golden" / "otel-synth"
EXP = [json.loads(x) for x in open(G / "expected.jsonl", encoding="utf-8")]
SYN = [json.loads(x) for x in open(S / "cases.jsonl", encoding="utf-8")]
CFG = load((ROOT / "examples" / "otel-demo" / ".ciselect.yml").read_text(encoding="utf-8"))
OWNER = owner_by_line((G / "compose.yaml").read_text(encoding="utf-8"))
EDGES = extract_edges(G / "compose.yaml", G / ".env")["env"]


def _decide(ch, mode):
    return decide(ch, CFG, mode, OWNER, EDGES, list(CFG.tests_list))


def golden_case(mid, mode):
    return _decide(parse((G / "patches" / f"{mid}.patch").read_text(encoding="utf-8")), mode)


@pytest.mark.parametrize("row", EXP, ids=lambda r: f"{r['case']}-{r['mode']}")
def test_golden_otel(row):
    assert golden_case(row["case"], row["mode"]) == row["out"]


@pytest.mark.parametrize("row", SYN, ids=lambda r: f"{r['case']}-{r['mode']}")
def test_golden_otel_synth(row):
    ch = parse((S / row["diff"]).read_text(encoding="utf-8"))
    assert _decide(ch, row["mode"]) == row["out"]
