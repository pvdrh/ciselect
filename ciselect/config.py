"""Đọc và kiểm .ciselect.yml (spec mục 5). Mọi lỗi là ConfigError; CLI đổi thành mã thoát 2."""
from dataclasses import dataclass

import yaml

MODES = ("b0p", "b1", "b1h", "b2")
GRAPHS = ("k8s", "compose", "render", "edges")
TOP = {"version", "mode", "services", "source_suffixes", "docs", "files", "contracts", "compose_env", "max_lines",
       "tests", "graph", "b2"}


class ConfigError(Exception):
    pass


@dataclass
class Config:
    mode: str
    services: dict
    files: dict
    suffixes: tuple | None
    docs: tuple
    contracts: tuple
    compose_env: str | None
    max_lines: int | None
    tests_root: str
    tests_glob: tuple | None
    tests_list: tuple | None
    touches: dict
    graph: dict | None
    k: int | None
    direction: str


def _keys(d, allowed, where):
    if not isinstance(d, dict):
        raise ConfigError(f"{where.rstrip('.') or 'cấu hình'} phải là một mapping")
    if extra := sorted(set(d) - allowed):
        raise ConfigError(f"khoá lạ: {where}{extra[0]}")


def _tup(v):
    t = tuple([v] if isinstance(v, str) else v)
    if not all(isinstance(x, str) for x in t):  # nạp được thì mọi PR sập ở fnmatchcase hay endswith
        raise TypeError(f"cần chuỗi hoặc danh sách chuỗi, gặp {v!r}")
    return t


def load(text):
    try:
        return _load(text)
    except (TypeError, KeyError, AttributeError) as e:  # sai kiểu phải là ConfigError, để config_invalid_base có tác dụng
        raise ConfigError(f"kiểu giá trị sai: {type(e).__name__}: {e}") from None


def _load(text):
    try:
        raw = yaml.safe_load(text)
    except yaml.YAMLError as e:
        raise ConfigError(f"YAML lỗi: {e}") from None
    _keys(raw, TOP, "")
    if raw.get("version") != 1:
        raise ConfigError("version phải là 1")
    if (mode := raw.get("mode")) not in MODES:
        raise ConfigError(f"mode phải là một trong {', '.join(MODES)}")
    svc = raw.get("services")
    if not isinstance(svc, dict) or not svc:
        raise ConfigError("services phải là mapping tên → tiền tố, không rỗng")
    if bad := [n for n in svc if not isinstance(n, str)]:
        raise ConfigError(f"tên service phải là chuỗi, gặp {bad[0]!r}; đặt trong dấu nháy nếu YAML hiểu thành số hay true/false")
    services = {n: list(_tup(p or [])) for n, p in svc.items()}
    seen = {}
    for n, ps in services.items():
        for p in ps:
            if not p.endswith("/"):
                raise ConfigError(f"tiền tố của {n} phải kết thúc bằng /: {p}")
            if p in seen:
                raise ConfigError(f"trùng tiền tố {p}: {seen[p]}, {n}")
            seen[p] = n
    files = {p: {"service": v, "generated": False} if isinstance(v, str)
             else {"service": v["service"], "generated": bool(v.get("generated", False))}
             for p, v in (raw.get("files") or {}).items()}
    t = raw.get("tests")
    _keys(t, {"root", "glob", "list", "touches"}, "tests.")
    if ("glob" in t) == ("list" in t):
        raise ConfigError("tests cần đúng một trong glob, list")
    if "root" in t and not (isinstance(t["root"], str) and t["root"].endswith("/")):
        raise ConfigError(f"tests.root phải kết thúc bằng / (chuỗi không rỗng), hoặc bỏ khoá này: {t['root']!r}")
    touches = {i: "*" if v == "*" else set(_tup(v)) for i, v in (t.get("touches") or {}).items()}
    used = [f["service"] for f in files.values()] + [s for v in touches.values() if v != "*" for s in v]
    if bad := [s for s in used if s not in services]:
        raise ConfigError(f"service lạ: {bad[0]}")
    ids = list(t.get("list") or []) + list(touches)
    if bad := [i for i in ids if "," in i or any(c.isspace() for c in i)]:
        raise ConfigError(f"ID test có dấu cách hoặc dấu phẩy: {bad[0]}")
    g = raw.get("graph")
    if g is not None:
        _keys(g, set(GRAPHS) | {"env_file"}, "graph.")
        if sum(k in g for k in GRAPHS) != 1:
            raise ConfigError("graph cần đúng một trong k8s, compose, render, edges")
    if mode == "b2" and g is None:
        raise ConfigError("mode b2 cần graph")
    b2 = raw.get("b2") or {}
    _keys(b2, {"k", "direction"}, "b2.")
    if (direction := b2.get("direction", "undirected")) not in ("callers", "undirected"):
        raise ConfigError("b2.direction phải là callers hoặc undirected")
    for name, v, typ, kind in (("max_lines", raw.get("max_lines"), int, "số nguyên"),
                               ("b2.k", b2.get("k", 1), int, "số nguyên"),
                               ("compose_env", raw.get("compose_env"), str, "đường dẫn")):
        if v is not None and type(v) is not typ:  # type(...) is int: loại cả true/false
            raise ConfigError(f"{name} phải là {kind} hoặc null")
    return Config(mode, services, files,
                  _tup(raw["source_suffixes"]) if "source_suffixes" in raw else None,
                  _tup(raw.get("docs", ["*.md"])), _tup(raw.get("contracts", [])), raw.get("compose_env"),
                  raw.get("max_lines"), t.get("root", ""),
                  _tup(t["glob"]) if "glob" in t else None, _tup(t["list"]) if "list" in t else None,
                  touches, g, b2.get("k", 1), direction)
