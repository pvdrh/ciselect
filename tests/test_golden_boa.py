"""Golden BoA (tiêu chí 7): diff commit thật + cạnh ở base đã tính sẵn, không cần git."""
import json
from pathlib import Path

import pytest

from ciselect.config import load
from ciselect.diff import parse
from ciselect.rules import decide

G = Path(__file__).parent / "golden" / "boa"
CFG = load((Path(__file__).parents[1] / "examples" / "bank-of-anthos" / ".ciselect.yml").read_text(encoding="utf-8"))
TESTS = sorted(CFG.touches)
ROWS = [json.loads(x) for x in open(G / "cases.jsonl", encoding="utf-8")]


@pytest.mark.parametrize("row", ROWS, ids=lambda r: f"{r['case'][:8]}-{r['mode']}")
def test_golden_boa(row):
    ch = parse((G / row["diff"]).read_text(encoding="utf-8"))
    edges = {tuple(e) for e in json.loads((G / row["edges"]).read_text(encoding="utf-8"))}
    assert decide(ch, CFG, row["mode"], [], edges, TESTS) == row["out"]
