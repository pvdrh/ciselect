# tests/test_select.py
import json

import pytest

from ciselect.cli import main

from conftest import git

CFG = """version: 1
mode: b1
services: {web: src/web/, api: src/api/}
tests: {root: e2e/, glob: "*.js", touches: {a.js: [web], b.js: [api]}}
"""
ZERO = "0" * 40


def run(capsys, *a):
    rc = main(["select", *a])
    out = capsys.readouterr().out
    return rc, json.loads(out) if rc == 0 else out


def test_in_scope_and_unmapped_test_is_all(repo, capsys):
    # c.js đã merge từ trước nhưng chưa khai touches (cấu hình lỗi thời) → coi như "*"
    base = repo.commit({".ciselect.yml": CFG, "src/web/x.py": "1", "e2e/a.js": "", "e2e/b.js": "", "e2e/c.js": ""})
    head = repo.commit({"src/web/x.py": "2"})
    rc, o = run(capsys, "--repo", str(repo), "--base", base, "--head", head)
    assert rc == 0 and o["build"] == ["web"] and o["tests"] == ["a.js", "c.js"]   # b.js chạm api


def test_pr_touching_test_dir_is_b0(repo, capsys):
    # thư mục test nằm ngoài mọi service: PR thêm hay sửa spec rơi về B0 (ghi trong README)
    base = repo.commit({".ciselect.yml": CFG, "src/web/x.py": "1", "e2e/a.js": ""})
    head = repo.commit({"src/web/x.py": "2", "e2e/c.js": ""})
    assert run(capsys, "--repo", str(repo), "--base", base, "--head", head)[1]["reason"] == "file_not_in_scope:e2e/c.js"


def test_non_ascii_paths(repo, capsys):  # git mặc định quotePath=true: tên có dấu bị đặt trong ngoặc kép
    base = repo.commit({".ciselect.yml": CFG, "src/web/tệp.py": "1", "docs/hướng-dẫn.md": "a", "e2e/a.js": ""})
    head = repo.commit({"docs/hướng-dẫn.md": "b"})
    assert run(capsys, "--repo", str(repo), "--base", base, "--head", head)[1]["reason"] == "docs_only"
    head2 = repo.commit({"src/web/tệp.py": "2"})
    assert run(capsys, "--repo", str(repo), "--base", head, "--head", head2)[1]["service"] == "web"


def test_root_null_at_base_is_config_invalid_base(repo, capsys):
    base = repo.commit({".ciselect.yml": CFG.replace("root: e2e/", "root: null"), "src/web/x.py": "1", "e2e/a.js": ""})
    head = repo.commit({".ciselect.yml": CFG})
    assert run(capsys, "--repo", str(repo), "--base", base, "--head", head)[1]["reason"] == "config_invalid_base"


def test_invalid_config_at_base_is_b0_when_head_valid(repo, capsys):
    base = repo.commit({".ciselect.yml": CFG + "khoa_la: 1\n", "src/web/x.py": "1", "e2e/a.js": ""})
    head = repo.commit({".ciselect.yml": CFG})
    assert run(capsys, "--repo", str(repo), "--base", base, "--head", head)[1]["reason"] == "config_invalid_base"
    head2 = repo.commit({".ciselect.yml": CFG + "khoa_la: 1\n"})
    assert main(["select", "--repo", str(repo), "--base", base, "--head", head2]) == 2


def test_config_new_and_no_base(repo, capsys):
    base = repo.commit({"src/web/x.py": "1", "e2e/a.js": ""})
    head = repo.commit({".ciselect.yml": CFG})
    assert run(capsys, "--repo", str(repo), "--base", base, "--head", head)[1]["reason"] == "config_new"
    assert run(capsys, "--repo", str(repo), "--base", ZERO, "--head", head)[1]["reason"] == "no_base"


def test_missing_config_everywhere_is_error(repo, capsys):
    base = repo.commit({"a": "1"})
    head = repo.commit({"a": "2"})
    assert run(capsys, "--repo", str(repo), "--base", base, "--head", head)[0] == 2


def test_missing_base_full_clone_is_b0(repo, capsys):  # force-push: before không còn
    head = repo.commit({".ciselect.yml": CFG, "e2e/a.js": ""})
    rc, o = run(capsys, "--repo", str(repo), "--base", "1" * 40, "--head", head)
    assert rc == 0 and o["reason"] == "base_unreachable" and o["tests"] == ["a.js"]


def test_missing_base_shallow_is_error(repo, capsys, tmp_path):
    repo.commit({".ciselect.yml": CFG, "e2e/a.js": "", "src/web/x.py": "1"})
    repo.commit({"src/web/x.py": "2"})
    sh = tmp_path / "sh"
    git(tmp_path, "clone", "-q", "--depth", "1", f"file://{repo}", str(sh))
    rc = main(["select", "--repo", str(sh), "--base", "HEAD~1", "--head", "HEAD"])
    assert rc == 2 and "fetch-depth: 0" in capsys.readouterr().err


def test_config_read_at_base_not_head(repo, capsys):
    base = repo.commit({".ciselect.yml": CFG, "src/web/x.py": "1", "e2e/a.js": ""})
    head = repo.commit({".ciselect.yml": CFG.replace("web: src/web/", "web: src/"), "src/web/x.py": "2"})
    assert run(capsys, "--repo", str(repo), "--base", base, "--head", head)[1]["reason"] == "file_not_in_scope:.ciselect.yml"


def test_select_empty_tests_is_error(repo, capsys):
    base = repo.commit({".ciselect.yml": CFG, "src/web/x.py": "1", "e2e/a.js": ""})
    git(repo, "rm", "-q", "e2e/a.js")
    git(repo, "commit", "-qm", "rm")
    head = git(repo, "rev-parse", "HEAD")
    rc = main(["select", "--repo", str(repo), "--base", base, "--head", head])
    assert rc == 2 and "không có test" in capsys.readouterr().err


def test_no_base_with_config_file(repo, capsys, tmp_path):
    head = repo.commit({"src/web/x.py": "1", "e2e/a.js": ""})
    f = tmp_path / "c.yml"
    f.write_text(CFG, encoding="utf-8")
    rc, o = run(capsys, "--repo", str(repo), "--base", ZERO, "--head", head, "--config-file", str(f))
    assert rc == 0 and o["reason"] == "no_base" and o["build"] == ["api", "web"]


def test_config_file_and_mode_override(repo, capsys, tmp_path):
    base = repo.commit({"src/web/x.py": "1", "e2e/a.js": ""})
    head = repo.commit({"src/web/x.py": "2"})
    f = tmp_path / "c.yml"
    f.write_text(CFG, encoding="utf-8")
    rc, o = run(capsys, "--repo", str(repo), "--base", base, "--head", head, "--config-file", str(f), "--mode", "b0p")
    assert rc == 0 and o["mode"] == "b0p" and o["tests"] == ["a.js"]


def test_formats(repo, capsys, tmp_path, monkeypatch):
    base = repo.commit({".ciselect.yml": CFG, "src/web/x.py": "1", "e2e/a.js": "", "e2e/b.js": "", "e2e/c.js": ""})
    head = repo.commit({"src/web/x.py": "2"})
    gh = tmp_path / "gh"
    monkeypatch.setenv("GITHUB_OUTPUT", str(gh))
    main(["select", "--repo", str(repo), "--base", base, "--head", head, "--format", "github"])
    assert 'tests=["a.js", "c.js"]' in gh.read_text() and "tests_csv=a.js,c.js" in gh.read_text()
    env = tmp_path / "ciselect.env"
    main(["select", "--repo", str(repo), "--base", base, "--head", head, "--format", "dotenv", "--out", str(env)])
    assert "CISELECT_E2E=true" in env.read_text() and "TESTS" not in env.read_text()  # dotenv của GitLab ≤ 5 KB
    assert (tmp_path / "ciselect-tests.txt").read_text() == "a.js\nc.js\n"


@pytest.mark.parametrize("fmt", ["github", "dotenv"])
def test_newline_in_service_name_is_error(repo, capsys, tmp_path, monkeypatch, fmt):
    head = repo.commit({"src/web/x.py": "1", "e2e/a.js": ""})
    f = tmp_path / "c.yml"
    f.write_text(CFG.replace("web:", '"we\\nb=1":').replace("[web]", '["we\\nb=1"]'), encoding="utf-8")
    gh = tmp_path / "gh"
    monkeypatch.setenv("GITHUB_OUTPUT", str(gh))
    out = tmp_path / "o.env"
    rc = main(["select", "--repo", str(repo), "--base", ZERO, "--head", head, "--config-file", str(f),
               "--format", fmt, "--out", str(out)])
    assert rc == 2 and "xuống dòng" in capsys.readouterr().err
    assert not gh.exists() and not out.exists() and not (tmp_path / "ciselect-tests.txt").exists()


# Cấu hình ở base hỏng hay sai kiểu thì về B0, không chặn PR sửa cấu hình
def test_type_error_at_base_is_b0_when_head_valid(repo, capsys):
    base = repo.commit({".ciselect.yml": CFG.replace("[web]", ""), "src/web/x.py": "1", "e2e/a.js": ""})
    head = repo.commit({".ciselect.yml": CFG})
    assert run(capsys, "--repo", str(repo), "--base", base, "--head", head)[1]["reason"] == "config_invalid_base"


COMPOSE = "services:\n  web:\n    build: ./src/web\n    environment:\n{env}  api:\n    build: ./src/api\n"
CFG_B2 = """version: 1
mode: b2
services: {web: src/web/, api: src/api/}
tests: {root: e2e/, glob: "*.js", touches: {a.js: [api]}}
graph: {compose: compose.yaml}
"""
SRC = {"src/web/x.py": "1", "src/api/y.py": "1", "e2e/a.js": "", "README.md": "a"}


def test_renamed_compose_does_not_block_later_prs(repo, capsys):
    cfg = CFG_B2 + "compose_env: compose.yaml\n"
    base = repo.commit({".ciselect.yml": cfg, "compose.yaml": COMPOSE.format(env="      - X=1\n"), **SRC})
    git(repo, "mv", "compose.yaml", "docker-compose.yml")
    git(repo, "commit", "-qm", "ren")
    pr1 = git(repo, "rev-parse", "HEAD")
    assert run(capsys, "--repo", str(repo), "--base", base, "--head", pr1)[1]["reason"] == "file_not_in_scope:compose.yaml"
    pr2 = repo.commit({".ciselect.yml": cfg.replace("compose.yaml", "docker-compose.yml")})  # sửa cấu hình theo tên mới
    rc, o = run(capsys, "--repo", str(repo), "--base", pr1, "--head", pr2)
    assert rc == 0 and o["reason"] == "file_not_in_scope:.ciselect.yml"
    git(repo, "checkout", "-q", pr1)
    git(repo, "mv", "docker-compose.yml", "compose.yaml")  # hoặc hoàn tác việc đổi tên: compose_env chưa có ở base
    git(repo, "commit", "-qm", "revert")
    pr3 = git(repo, "rev-parse", "HEAD")
    rc, o = run(capsys, "--repo", str(repo), "--base", pr1, "--head", pr3)
    assert rc == 0 and o["reason"] == "file_not_in_scope:compose.yaml"


def test_broken_graph_read_only_when_needed(repo, capsys):
    base = repo.commit({".ciselect.yml": CFG_B2.replace("compose.yaml", "missing.yaml"), **SRC})
    head = repo.commit({"README.md": "b"})
    assert run(capsys, "--repo", str(repo), "--base", base, "--head", head)[1]["reason"] == "docs_only"
    head2 = repo.commit({"src/web/x.py": "2"})  # b2 trong phạm vi: cần đồ thị, không đọc được → mã 2
    rc = main(["select", "--repo", str(repo), "--base", head, "--head", head2])
    assert rc == 2 and "đồ thị" in capsys.readouterr().err


@pytest.mark.parametrize("env", ["      API: http://api:8080\n", "      - API=http://api:8080\n"], ids=["mapping", "list"])
def test_compose_environment_mapping_and_list(repo, capsys, env):
    base = repo.commit({".ciselect.yml": CFG_B2, "compose.yaml": COMPOSE.format(env=env), **SRC})
    head = repo.commit({"src/web/x.py": "2"})
    rc, o = run(capsys, "--repo", str(repo), "--base", base, "--head", head)
    assert rc == 0 and o["tests"] == ["a.js"]  # web gọi api, k = 1
