"""V1 (plan C, C3a): trích đồ thị gọi giữa service từ compose + .env, không dùng SERVICE_EDGES.

Nút = service có `build:` (service ứng dụng). Hai nguồn cạnh (s, t) = "s gọi t":
- env: biến môi trường của s chứa địa chỉ có host là t (giá trị inline hoặc lấy từ .env, nội suy ${VAR});
- depends_on: s khai báo depends_on t.
Proto không cho thêm cạnh: mọi service dùng chung pb/demo.proto (b0-notes).

Chạy: python extract.py DEMO_DIR OUT_DIR → OUT_DIR/table.csv (precision/recall so với SERVICE_EDGES scope minimal).
"""
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlparse

import yaml

from .diff import _git, ls, show


def load_env(path):
    env = {}
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip()
    return env


def _var(m, env):
    name, op, default = m.groups()
    v = env.get(name)
    if op == ":-":  # Compose: ${VAR:-x} khi VAR thiếu hoặc rỗng, ${VAR-x} khi VAR thiếu
        return v or default
    if op == "-":
        return default if v is None else v
    return v or ""


def resolve(value, env):
    for _ in range(10):  # nội suy lồng nhau, ví dụ LOCUST_HOST=http://${FRONTEND_PROXY_ADDR}
        value = re.sub(r"\$\{(\w+)(?:(:?-)([^$}]*))?\}", lambda m: _var(m, env), value)
    return value


def host_of(value):
    return urlparse(value if "://" in value else "//" + value).hostname


def extract_edges(compose_path, env_path):
    services = yaml.safe_load(Path(compose_path).read_text(encoding="utf-8"))["services"]
    env = load_env(env_path)
    apps = {n for n, s in services.items() if "build" in s}
    edges = {"env": set(), "depends_on": set()}
    for name in apps:
        s = services[name]
        env_items = s.get("environment") or []
        if isinstance(env_items, dict):  # dạng mapping KEY: giá trị của Compose, giá trị rỗng thì lấy từ .env
            env_items = [k if v is None else f"{k}={v}" for k, v in env_items.items()]
        for item in env_items:
            key, _, val = item.partition("=")
            host = host_of(resolve(val if _ else env.get(key, ""), env))
            if host in apps and host != name:
                edges["env"].add((name, host))
        edges["depends_on"] |= {(name, t) for t in s.get("depends_on", {}) if t in apps}
    return edges


def k8s_edges(docs):
    """Plan 2026-11-21: cạnh s → t của manifest k8s, cùng luật "giá trị env có host là t" như extract_edges.

    Nút = Deployment, StatefulSet. Env của container: `value` viết thẳng và ConfigMap nạp qua `envFrom.configMapRef`.
    Bỏ tiền tố `jdbc:` trước khi lấy host. Tài liệu trùng tên gộp theo tên. Không đọc initContainers.
    """
    docs = [x for x in docs if x]
    cms = {x["metadata"]["name"]: x.get("data") or {} for x in docs if x.get("kind") == "ConfigMap"}
    work = {x["metadata"]["name"]: x["spec"]["template"]["spec"] for x in docs
            if x.get("kind") in ("Deployment", "StatefulSet")}
    edges = set()
    for s, pod in work.items():
        for c in pod.get("containers", []):
            vals = [e.get("value", "") for e in c.get("env", [])]
            vals += [v for r in c.get("envFrom", []) if "configMapRef" in r
                     for v in cms.get(r["configMapRef"]["name"], {}).values()]
            edges |= {(s, h) for v in vals if (h := host_of(str(v).removeprefix("jdbc:"))) in work and h != s}
    return edges


class GraphError(Exception):
    pass


def compose_edges(compose_text, env_text):
    """Như extract_edges của luận văn nhưng nhận nội dung tệp. Chỉ trả cạnh env (B2 dùng cạnh env, C3)."""
    with tempfile.TemporaryDirectory() as tmp:
        c, e = Path(tmp, "compose.yaml"), Path(tmp, ".env")
        c.write_text(compose_text, encoding="utf-8")
        e.write_text(env_text, encoding="utf-8")
        return extract_edges(c, e)["env"]


def edges_at(repo, ref, g):
    """Đồ thị ở commit ref (#40: luôn là base). Mọi lỗi đọc/phân tích đều thành GraphError."""
    try:
        return _edges_at(repo, ref, g)
    except (subprocess.CalledProcessError, yaml.YAMLError) as e:
        src = next((k for k in ("compose", "k8s", "render") if k in g), "?")
        raise GraphError(f"không đọc được đồ thị {src} ở {ref}: {getattr(e, 'stderr', None) or e}".strip()[:500]) from e


def _edges_at(repo, ref, g):
    if "edges" in g:
        return {tuple(x) for x in g["edges"]}
    if "compose" in g:
        return compose_edges(show(repo, ref, g["compose"]), show(repo, ref, g["env_file"]) if "env_file" in g else "")
    if "k8s" in g:
        d = g["k8s"].rstrip("/")
        return k8s_edges([x for n in ls(repo, ref, d) if n.endswith((".yaml", ".yml"))
                          for x in yaml.safe_load_all(show(repo, ref, f"{d}/{n}"))])
    with tempfile.TemporaryDirectory() as tmp:
        wt = Path(tmp, "wt")
        _git(repo, "worktree", "add", "-q", "--detach", str(wt), ref)
        try:
            r = subprocess.run(g["render"], shell=True, cwd=wt, capture_output=True, text=True, encoding="utf-8")
        finally:
            _git(repo, "worktree", "remove", "--force", str(wt))
    if r.returncode:
        raise GraphError(f"lệnh render lỗi (mã {r.returncode}): {r.stderr.strip()[:500]}")
    docs = [x for x in yaml.safe_load_all(r.stdout) if x]
    if not docs:
        raise GraphError("lệnh render in rỗng")
    return k8s_edges(docs)
