# tests/test_check_init.py
from ciselect.check import run
from ciselect.config import load
from ciselect.init import draft

CFG = """version: 1
mode: b2
services: {web: src/web/, api: src/api/, gone: src/gone/}
tests: {root: e2e/, glob: "*.js", touches: {a.js: [web], old.js: [api]}}
graph: {edges: [[web, api]]}
"""


def test_check_errors_and_warnings(repo):
    ref = repo.commit({"src/web/x.py": "", "src/api/y.py": "", "e2e/a.js": "", "e2e/b.js": "",
                       "tools/Dockerfile": "FROM x"})
    errors, warns = run(repo, ref, load(CFG))
    assert any("src/gone/" in e for e in errors)          # thư mục service không tồn tại
    assert any("old.js" in e for e in errors)             # touches nhắc test không còn
    assert any("gone" in e and "đồ thị" in e for e in errors)  # b2: service thiếu nút
    assert any("b.js" in w for w in warns)                # test chưa khai touches
    assert any("tools/" in w for w in warns)              # Dockerfile ngoài mọi service


def test_init_from_compose(repo):
    # kiểu OTel: context là gốc repo, đường dẫn Dockerfile lấy từ biến trong .env
    ref = repo.commit({"compose.yaml": ("services:\n  web:\n    build:\n      context: ./\n      dockerfile: ${WEB_DF}\n"
                                        "  api:\n    build: ./src/api\n  db:\n    image: postgres\n"),
                       ".env": "WEB_DF=src/web/Dockerfile\n", "src/web/Dockerfile": "FROM x", "src/api/Dockerfile": "FROM x"})
    c = load(draft(repo, ref).replace("tests: {}", "tests: {list: [t]}"))
    assert c.services == {"web": ["src/web/"], "api": ["src/api/"]}
    assert c.graph == {"compose": "compose.yaml", "env_file": ".env"}


def test_init_from_k8s(repo):
    dep = "apiVersion: apps/v1\nkind: Deployment\nmetadata: {{name: {}}}\nspec: {{template: {{spec: {{containers: []}}}}}}\n"
    ref = repo.commit({"k8s/a.yaml": dep.format("web") + "---\n" + dep.format("api"),
                       "extras/k8s/x.yaml": dep.format("web"),               # ít workload hơn: không được chọn
                       "src/web/app.py": "", "src/svc/api/pom.xml": "",      # api dùng Jib, không có Dockerfile
                       ".github/workflows/ui-tests/Dockerfile": "FROM x"})   # không phải service
    c = load(draft(repo, ref).replace("tests: {}", "tests: {list: [t]}"))
    assert c.services == {"api": ["src/svc/api/"], "web": ["src/web/"]} and c.graph == {"k8s": "k8s"}


# Các ca biên của check và init: lỗi kiểu, tệp thiếu, id test có dấu cách, in UTF-8 qua pipe
import os  # noqa: E402
import subprocess  # noqa: E402
import sys  # noqa: E402
from pathlib import Path  # noqa: E402

import pytest  # noqa: E402

from ciselect.cli import main  # noqa: E402

B1 = "version: 1\nmode: b1\nservices: {web: src/web/}\ntests: {root: e2e/, glob: \"*.js\", touches: {a.js: [web]}}\n"


@pytest.mark.parametrize("cfg", [B1.replace("[web]", ""), B1 + 'max_lines: "100"\n', B1 + 'b2: {k: "2"}\n'])
def test_check_type_errors_exit_2(repo, tmp_path, capsys, cfg):
    ref = repo.commit({"src/web/x.py": "", "e2e/a.js": ""})
    f = tmp_path / "c.yml"
    f.write_text(cfg, encoding="utf-8")
    assert main(["check", "--repo", repo, "--ref", ref, "--config-file", str(f)]) == 2
    assert "không mong đợi" not in capsys.readouterr().err


def test_check_compose_env_missing(repo):
    ref = repo.commit({"src/web/x.py": "", "e2e/a.js": ""})
    errors, _ = run(repo, ref, load(B1 + "compose_env: compose.yaml\n"))
    assert any("compose_env" in e and "compose.yaml" in e for e in errors)


def test_check_glob_ids_with_space_or_comma(repo):  # sẽ làm hỏng tests_list, tests_csv
    ref = repo.commit({"src/web/x.py": "", "e2e/a.js": "", "e2e/b c.js": "", "e2e/d,e.js": ""})
    errors, _ = run(repo, ref, load(B1))
    assert any("b c.js" in e for e in errors) and any("d,e.js" in e for e in errors) and not any("a.js" in e for e in errors)


def test_init_compose_without_build_is_not_b2(repo):  # compose chỉ có image: không đặt graph compose
    ref = repo.commit({"compose.yaml": "services:\n  db:\n    image: postgres\n", "src/web/Dockerfile": "FROM x"})
    c = load(draft(repo, ref).replace("tests: {}", "tests: {list: [t]}"))
    assert c.mode == "b1" and c.graph is None and c.services == {"web": ["src/web/"]}


def test_utf8_output_on_cp1252_pipe(repo, tmp_path):  # console Windows: init > tệp, check có cảnh báo, stderr
    ref = repo.commit({"src/web/Dockerfile": "FROM x"})
    env = {k: v for k, v in os.environ.items() if k != "PYTHONUTF8"} | {"PYTHONIOENCODING": "cp1252"}
    cli = [sys.executable, "-m", "ciselect.cli"]
    root = Path(__file__).parents[1]
    r = subprocess.run([*cli, "init", "--repo", repo, "--ref", ref], capture_output=True, env=env, cwd=root)
    assert r.returncode == 0 and "Điền tests" in r.stdout.decode("utf-8")
    f = tmp_path / "c.yml"
    f.write_text(B1.replace("version: 1", "version: 2"), encoding="utf-8")
    r = subprocess.run([*cli, "check", "--repo", repo, "--config-file", str(f)], capture_output=True, env=env, cwd=root)
    assert r.returncode == 2 and "version phải là 1" in r.stderr.decode("utf-8")
