"""B0, B0′, B1, B1h, B2 (chép từ experiments/ts02/selection/baselines.py, evaluate.py của luận văn, #32, C5)."""
from collections import defaultdict
from dataclasses import dataclass, field

from .comments import comment_only
from .scope import is_doc, scope


@dataclass
class Decision:
    build: set  # (i)
    e2e: bool  # (ii)
    tests: set = field(default_factory=set)  # (iii)


def reach(edges, s, k, direction):
    """Service cách s tối đa k bước (k = None: ∞). callers: đi ngược chiều gọi; undirected: cả hai chiều."""
    nbr = defaultdict(set)
    for a, b in edges:
        nbr[b].add(a)
        if direction == "undirected":
            nbr[a].add(b)
    seen, frontier, step = {s}, {s}, 0
    while frontier and (k is None or step < k):
        frontier = {n for f in frontier for n in nbr[f]} - seen
        seen |= frontier
        step += 1
    return seen - {s}


def touching(tests, touches, svcs):
    """Test chạm ít nhất một service trong svcs. Test chưa khai trong touches coi như "*" (spec mục 6)."""
    return {t for t in tests if (v := touches.get(t, "*")) == "*" or svcs & v}


def _out(mode, sc_in, service, reason, d):
    return {"mode": mode, "in_scope": sc_in, "service": service, "reason": reason,
            "build": sorted(d.build), "e2e": d.e2e, "tests": sorted(d.tests)}


def b0_out(cfg, tests, mode, reason):
    return _out(mode, False, None, reason, Decision(set(cfg.services), True, set(tests)))


def decide(changes, cfg, mode, owner, edges, tests):
    sc = scope(changes, cfg, owner)
    if sc.reason == "docs_only":
        return _out(mode, True, None, "docs_only", Decision(set(), False, set()))
    if not sc.in_scope:
        return b0_out(cfg, tests, mode, sc.reason)
    s = sc.service
    if mode == "b0p":
        d = Decision({s}, True, set(tests))
    elif mode == "b1h" and comment_only([c for c in changes if not is_doc(c.path, cfg)]):
        d = Decision({s}, False, set())
    else:
        svcs = {s} | (reach(edges, s, cfg.k, cfg.direction) if mode == "b2" else set())
        t = touching(tests, cfg.touches, svcs)
        d = Decision({s}, bool(t), t)
    return _out(mode, True, s, "ok", d)
