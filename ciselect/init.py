"""ciselect init (spec mục 8): nháp .ciselect.yml, in ra stdout, không ghi đè tệp nào.

Thứ tự nguồn: compose (build.context, hoặc thư mục của build.dockerfile khi context là gốc repo), manifest k8s
(tên Deployment/StatefulSet, tiền tố là thư mục cùng tên nông nhất), cuối cùng là thư mục có Dockerfile. Bỏ .github/.
"""
from collections import Counter

import yaml

from .diff import ls, show
from .graph import resolve

COMPOSE = ("compose.yaml", "compose.yml", "docker-compose.yaml", "docker-compose.yml")
WORKLOADS = ("Deployment", "StatefulSet")


def _env(text):
    return {k.strip(): v.strip() for k, sep, v in (x.partition("=") for x in text.splitlines())
            if sep and not k.lstrip().startswith("#")}


def _compose(repo, ref, tree, comp):
    env = _env(show(repo, ref, ".env")) if ".env" in tree else {}
    out = {}
    for n, s in (yaml.safe_load(show(repo, ref, comp)).get("services") or {}).items():
        b = s.get("build")
        if not b:
            continue
        ctx = resolve(b if isinstance(b, str) else b.get("context", "."), env).removeprefix("./").strip("/")
        df = "" if isinstance(b, str) else resolve(b.get("dockerfile", ""), env).removeprefix("./")
        d = ctx if ctx not in ("", ".") else (df.rsplit("/", 1)[0] if "/" in df else "")
        if d:
            out[n] = [d.strip("/") + "/"]
    return out


def _k8s(repo, ref, tree):
    count, names = Counter(), {}
    for x in tree:
        if x.endswith((".yaml", ".yml")) and not x.startswith(".github/"):
            try:
                docs = [d for d in yaml.safe_load_all(show(repo, ref, x)) if isinstance(d, dict)]
            except yaml.YAMLError:
                continue
            w = [d["metadata"]["name"] for d in docs if d.get("kind") in WORKLOADS]
            if w:
                d = x.rsplit("/", 1)[0] if "/" in x else ""
                count[d] += len(w)
                names.setdefault(d, set()).update(w)
    if not count:
        return None, {}
    best = count.most_common(1)[0][0]  # thư mục nhiều workload nhất, không theo thứ tự chữ cái
    dirs = {"/".join(x.split("/")[:i]) for x in tree if not x.startswith(".github/") for i in range(1, x.count("/") + 1)}
    svc = {}
    for n in sorted(names[best]):
        hits = sorted((p for p in dirs if p.rsplit("/", 1)[-1] == n), key=lambda p: p.count("/"))
        ok = hits and (len(hits) == 1 or hits[0].count("/") < hits[1].count("/"))
        svc[n] = [hits[0] + "/"] if ok else []  # không rõ thì để trống, người dùng điền
    return best, svc


def draft(repo, ref):
    tree = ls(repo, ref, "", recursive=True)
    comp = next((c for c in COMPOSE if c in tree), None)
    services = _compose(repo, ref, tree, comp) if comp else {}
    if services:  # compose không có service nào có build: thì xét tiếp k8s, rồi Dockerfile
        graph = {"compose": comp, **({"env_file": ".env"} if ".env" in tree else {})}
    else:
        k8s_dir, services = _k8s(repo, ref, tree)
        graph = {"k8s": k8s_dir} if k8s_dir else None
    if not services:
        for d in sorted({x.rsplit("/", 1)[0] for x in tree if x.endswith("/Dockerfile") and not x.startswith(".github/")}):
            services[d.rsplit("/", 1)[-1]] = [d + "/"]
    body = yaml.safe_dump({"version": 1, "mode": "b2" if graph else "b1", "services": services,
                           **({"graph": graph} if graph else {})}, allow_unicode=True, sort_keys=False)
    return ("# Nháp do `ciselect init` sinh. Điền tests theo INTEGRATE.md, rồi chạy `ciselect check`.\n"
            + body + "tests: {}\n")
