"""B0, B0′, B1, B1h, B2 (chép từ experiments/ts02/selection/baselines.py, evaluate.py của luận văn, #32, C5)."""
from collections import defaultdict
from dataclasses import dataclass, field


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
