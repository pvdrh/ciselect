"""ciselect check: kiểm .ciselect.yml với cây thư mục ở một commit."""
from fnmatch import fnmatchcase as fnmatch

from .diff import ls
from .graph import GraphError, edges_at


def run(repo, ref, cfg):
    errors, warns = [], []
    tree = ls(repo, ref, "", recursive=True)
    for s, ps in cfg.services.items():
        errors += [f"thư mục của {s} không tồn tại: {p}" for p in ps if not any(x.startswith(p) for x in tree)]
    if cfg.tests_list is not None:
        tests = list(cfg.tests_list)
    else:
        r = cfg.tests_root
        tests = [x[len(r):] for x in tree if x.startswith(r) and any(fnmatch(x[len(r):], g) for g in cfg.tests_glob)]
        if not tests:
            errors.append(f"tests.glob không khớp tệp nào dưới {r or 'gốc repo'}")
    errors += [f"ID test có dấu cách hoặc dấu phẩy: {t}" for t in tests if "," in t or any(c.isspace() for c in t)]
    errors += [f"touches nhắc test không còn: {t}" for t in cfg.touches if t not in tests]
    if cfg.compose_env and cfg.compose_env not in tree:
        errors.append(f"compose_env không tồn tại: {cfg.compose_env}")
    warns += [f"test chưa khai touches (coi như mọi service): {t}" for t in tests if t not in cfg.touches]
    def svcs_of(t):  # walrus không được đặt trong iterable của comprehension (PEP 572)
        v = cfg.touches.get(t, "*")
        return cfg.services if v == "*" else v
    covered = {s for t in tests for s in svcs_of(t)}
    warns += [f"service không có test nào, B1 sẽ bỏ e2e: {s}" for s in cfg.services if s not in covered]
    prefixes = [p for ps in cfg.services.values() for p in ps]
    dirs = {x.rsplit("/", 1)[0] + "/" for x in tree if x.endswith("/Dockerfile")}
    warns += [f"thư mục có Dockerfile chưa thuộc service nào: {d}" for d in sorted(dirs)
              if not any(d.startswith(p) for p in prefixes) and not any(f.startswith(d) for f in cfg.files)]
    if cfg.graph is not None and cfg.mode == "b2":
        try:
            nodes = {n for e in edges_at(repo, ref, cfg.graph) for n in e}
            errors += [f"service {s} không có nút trong đồ thị" for s in cfg.services if s not in nodes]
        except (GraphError, OSError) as e:
            errors.append(f"không đọc được đồ thị: {e}")
    return errors, warns
