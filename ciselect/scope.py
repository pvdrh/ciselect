"""Luật phạm vi của bản luận văn, đọc từ Config. Ngoài phạm vi thì về B0."""
from dataclasses import dataclass
from fnmatch import fnmatchcase  # fnmatch thường không phân biệt hoa thường trên Windows, khác CI Linux


@dataclass
class Scope:
    in_scope: bool
    service: str | None
    reason: str
    n_files: int = 0
    n_lines: int = 0  # không gồm mã sinh tự động như stub


def is_doc(path, cfg):
    return any(fnmatchcase(path, p) for p in cfg.docs)


def prefix_owner(path, cfg):
    if cfg.suffixes is not None and not path.endswith(cfg.suffixes):
        return None
    hits = [(p, s) for s, ps in cfg.services.items() for p in ps if path.startswith(p)]
    return max(hits, key=lambda h: len(h[0]))[1] if hits else None


def scope(changes, cfg, compose_owner):
    changes = [c for c in changes if not is_doc(c.path, cfg)]
    if not changes:
        return Scope(True, None, "docs_only")
    svcs, stub_svcs, proto, n_files, n_lines = set(), set(), False, 0, 0
    for c in changes:
        if c.path in cfg.contracts:
            proto = True
        elif c.path == cfg.compose_env:
            owners = {compose_owner[i - 1] if 0 < i <= len(compose_owner) else (None, False) for i in c.old_lines}
            if not all(env for _, env in owners):
                return Scope(False, None, f"file_not_in_scope:{c.path}")
            svcs |= {s for s, _ in owners}
        elif c.path in cfg.files:
            f = cfg.files[c.path]
            svcs.add(f["service"])
            if f["generated"]:
                stub_svcs.add(f["service"])
                continue
        elif owner := prefix_owner(c.path, cfg):
            svcs.add(owner)
        else:
            return Scope(False, None, f"file_not_in_scope:{c.path}")
        n_files += 1
        n_lines += c.added + c.removed
    if len(svcs) > 1:
        return Scope(False, None, "multi_service")
    if proto and (not svcs or svcs != stub_svcs):
        return Scope(False, None, "proto_without_stub")
    if cfg.max_lines is not None and n_lines > cfg.max_lines:
        return Scope(False, None, "too_large")
    if not svcs:
        return Scope(False, None, "no_service")
    return Scope(True, svcs.pop(), "ok", n_files, n_lines)
