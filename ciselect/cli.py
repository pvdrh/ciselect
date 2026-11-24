"""ciselect: ba lệnh select, check, init. Mã thoát: 0 được, 1 check có lỗi, 2 lỗi cấu hình hoặc git."""
import argparse
import json
import os
import subprocess
import sys
from fnmatch import fnmatchcase
from pathlib import Path

from . import config as C
from .compose_owner import owner_by_line
from .diff import changes, has_commit, is_shallow, ls, show
from .graph import GraphError, edges_at
from .rules import b0_out, decide
from .scope import scope

ZERO = "0" * 40


def _cfg_at(repo, ref, path):
    try:
        return C.load(show(repo, ref, path))
    except subprocess.CalledProcessError:
        return None


def resolve_tests(repo, ref, cfg):
    if cfg.tests_list is not None:
        return list(cfg.tests_list)
    root = cfg.tests_root
    paths = ls(repo, ref, root.rstrip("/"), recursive=True) if root else ls(repo, ref, "", recursive=True)
    return sorted(p[len(root):] for p in paths if any(fnmatchcase(p[len(root):], g) for g in cfg.tests_glob))


def outputs(o):
    return {"build": json.dumps(o["build"]), "e2e": str(o["e2e"]).lower(), "tests": json.dumps(o["tests"]),
            "build_list": " ".join(o["build"]), "tests_list": " ".join(o["tests"]),
            "tests_csv": ",".join(o["tests"]), "reason": o["reason"]}


def _emit(o, fmt, out):
    print(json.dumps(o, ensure_ascii=False))
    if fmt == "json":
        return
    kv = outputs(o)
    for k, v in kv.items():  # xuống dòng trong giá trị sẽ chèn thêm khoá vào $GITHUB_OUTPUT / dotenv
        if "\n" in v or "\r" in v:
            raise C.ConfigError(f"giá trị output chứa ký tự xuống dòng: {k}")
    if fmt == "github":
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
            f.write("".join(f"{k}={v}\n" for k, v in kv.items()))
        return
    # GitLab giới hạn dotenv 5 KB (docs.gitlab.com, dotenv_variables). Danh sách test của OTel khi về B0 đã ~3 KB,
    # nên test ghi ra tệp riêng cạnh tệp dotenv, job sau đọc qua artifact.
    out = Path(out or "ciselect.env")
    body = "".join(f"CISELECT_{k.upper()}={kv[k]}\n" for k in ("build_list", "e2e", "reason"))
    if len(body.encode()) > 4096:
        raise C.ConfigError(f"dotenv {len(body.encode())} byte, vượt giới hạn của GitLab")
    out.write_text(body, encoding="utf-8")
    (out.parent / "ciselect-tests.txt").write_text("".join(t + "\n" for t in o["tests"]), encoding="utf-8")


def select(a):
    file_cfg = C.load(open(a.config_file, encoding="utf-8").read()) if a.config_file else None
    if a.base == ZERO:  # push nhánh mới: không có base để so
        cfg, reason = file_cfg or _cfg_at(a.repo, a.head, a.config), "no_base"
    elif not has_commit(a.repo, a.base):
        if is_shallow(a.repo):
            raise C.ConfigError(f"không có commit base {a.base}: repo là clone nông, checkout cần fetch-depth: 0")
        cfg, reason = file_cfg or _cfg_at(a.repo, a.head, a.config), "base_unreachable"  # force-push
    else:
        try:
            cfg, reason = file_cfg or _cfg_at(a.repo, a.base, a.config), None
        except C.ConfigError:  # cấu hình ở base hỏng: không để mọi PR, kể cả PR sửa nó, cùng đỏ
            cfg, reason = _cfg_at(a.repo, a.head, a.config), "config_invalid_base"
        if cfg is None:
            cfg, reason = _cfg_at(a.repo, a.head, a.config), "config_new"
    if cfg is None:
        raise C.ConfigError(f"không có {a.config} ở base lẫn head")
    mode = a.mode or cfg.mode
    tests = resolve_tests(a.repo, a.head, cfg)
    if not tests:
        raise C.ConfigError("không có test nào khớp tests ở head")
    if reason:
        return b0_out(cfg, tests, mode, reason)
    if mode == "b2" and cfg.graph is None:
        raise C.ConfigError("mode b2 cần graph")
    # compose_env và đồ thị chỉ đọc khi cần: tệp đổi tên sau base không được chặn PR sửa cấu hình
    ch, owner = changes(a.repo, a.base, a.head), []
    if any(c.path == cfg.compose_env for c in ch):
        try:
            owner = owner_by_line(show(a.repo, a.base, cfg.compose_env))
        except subprocess.CalledProcessError:  # chưa có ở base: mọi dòng là dòng thêm, scope ra B0 dù owner rỗng
            pass
    need = mode == "b2" and scope(ch, cfg, owner).reason == "ok"
    return decide(ch, cfg, mode, owner, edges_at(a.repo, a.base, cfg.graph) if need else None, tests)


def main(argv=None):
    for f in (sys.stdout, sys.stderr):  # console cp1252 của Windows không in được tiếng Việt
        if hasattr(f, "reconfigure"):  # StringIO của redirect_stdout không có reconfigure
            f.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(prog="ciselect", description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    repo = "đường dẫn repo git, mặc định thư mục hiện tại"
    s = sub.add_parser("select", help="chọn service cần build và test e2e cần chạy cho một diff")
    s.add_argument("--repo", default=".", help=repo)
    s.add_argument("--base", required=True, help="commit gốc để so, thường là base của pull request")
    s.add_argument("--head", required=True, help="commit cần chọn build và test")
    s.add_argument("--config", default=".ciselect.yml", help="đường dẫn .ciselect.yml trong repo, đọc ở commit base")
    s.add_argument("--config-file", help="đọc cấu hình từ tệp trên đĩa thay vì từ git")
    s.add_argument("--mode", choices=C.MODES, help="ghi đè mode trong cấu hình")
    s.add_argument("--format", choices=("json", "github", "dotenv"), default="json",
                   help="json: chỉ in stdout; github: ghi thêm vào $GITHUB_OUTPUT; dotenv: ghi tệp dotenv cho GitLab")
    s.add_argument("--out", help="tệp dotenv khi --format dotenv, mặc định ciselect.env")
    k = sub.add_parser("check", help="kiểm .ciselect.yml với cây thư mục ở một commit")
    k.add_argument("--repo", default=".", help=repo)
    k.add_argument("--ref", default="HEAD", help="commit để đọc cây thư mục, mặc định HEAD")
    k.add_argument("--config", default=".ciselect.yml", help="đường dẫn .ciselect.yml trong repo, đọc ở --ref")
    k.add_argument("--config-file", help="đọc cấu hình từ tệp trên đĩa, cho repo chưa commit cấu hình")
    i = sub.add_parser("init", help="in nháp .ciselect.yml ra stdout, không ghi tệp")
    i.add_argument("--repo", default=".", help=repo)
    i.add_argument("--ref", default="HEAD", help="commit để đọc cây thư mục, mặc định HEAD")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "select":
            _emit(select(a), a.format, a.out)
            return 0
        if a.cmd == "check":
            from .check import run
            text = open(a.config_file, encoding="utf-8").read() if a.config_file else show(a.repo, a.ref, a.config)
            errors, warns = run(a.repo, a.ref, C.load(text))
            for w in warns:
                print(f"cảnh báo: {w}")
            for e in errors:
                print(f"lỗi: {e}")
            return 1 if errors else 0
        if a.cmd == "init":
            from .init import draft
            print(draft(a.repo, a.ref), end="")
            return 0
    except (C.ConfigError, GraphError) as e:
        print(f"ciselect: {e}", file=sys.stderr)
        return 2
    except subprocess.CalledProcessError as e:
        print(f"ciselect: git lỗi: {(e.stderr or str(e)).strip()}", file=sys.stderr)
        return 2
    except Exception as e:  # lỗi không lường trước: vẫn thoát 2 để CI đỏ, không in traceback mã 1
        print(f"ciselect: lỗi không mong đợi: {type(e).__name__}: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":  # cho `python -m ciselect.cli`
    raise SystemExit(main())
