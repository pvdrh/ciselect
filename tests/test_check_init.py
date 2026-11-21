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
