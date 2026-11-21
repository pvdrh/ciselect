import dataclasses
import subprocess
from pathlib import Path

from ciselect.compose_owner import owner_by_line
from ciselect.config import load
from ciselect.diff import changes, parse
from ciselect.scope import scope

COMPOSE = """\
x-default-logging: &logging
  driver: "json-file"

services:
  cart:
    image: cart
    deploy:
      resources:
        limits:
          memory: 20M
    environment:
      - CART_PORT
      - FLAGD_HOST
    depends_on:
      - valkey
  checkout:
    image: checkout
    environment:
      - CART_ADDR
"""
OWN = owner_by_line(COMPOSE)
OTEL_LIKE = load("""
version: 1
mode: b1
services: {cart: [], checkout: []}
docs: ["*.md", ".chloggen/*", ".lychee.toml"]
files:
  src/cart/src/services/CartService.cs: cart
  src/checkout/main.go: checkout
  src/checkout/genproto/oteldemo/demo.pb.go: {service: checkout, generated: true}
contracts: [pb/demo.proto]
compose_env: compose.yaml
tests: {list: [t]}
""")


def d(path, body, header="@@ -10,1 +10,1 @@"):
    return f"diff --git a/{path} b/{path}\n--- a/{path}\n+++ b/{path}\n{header}\n{body}\n"


EDIT_CART = d("src/cart/src/services/CartService.cs", "-a\n+b")
EDIT_CHECKOUT = d("src/checkout/main.go", "-a\n+b")


def run(text, max_lines=None):
    return scope(parse(text), dataclasses.replace(OTEL_LIKE, max_lines=max_lines), OWN)


def test_parse_counts_lines_and_old_positions():
    (c,) = parse(d("f.go", " ctx\n-old\n+new\n+new2\n ctx", "@@ -5,3 +5,4 @@"))
    assert (c.path, c.added, c.removed) == ("f.go", 2, 1)
    assert c.old_lines == [6, 6, 6]  # dòng xoá ở 6; dòng thêm neo vào dòng cũ ngay trước (6)


def test_parse_binary_file():
    (c,) = parse("diff --git a/img.png b/img.png\nBinary files a/img.png and b/img.png differ\n")
    assert (c.path, c.added, c.removed) == ("img.png", 0, 0)


def test_owner_by_line_marks_environment_only():
    at = lambda n: OWN[n - 1]  # số dòng 1-based trong COMPOSE
    assert at(11) == ("cart", True)        # "    environment:"
    assert at(13) == ("cart", True)        # "      - FLAGD_HOST"
    assert at(10) == ("cart", False)       # "          memory: 20M"
    assert at(14) == ("cart", False)       # "    depends_on:"
    assert at(19) == ("checkout", True)    # "      - CART_ADDR"
    assert at(2) == (None, False)          # x-default-logging


def test_single_service_code_in_scope():
    s = run(EDIT_CART)
    assert (s.in_scope, s.service, s.reason, s.n_files, s.n_lines) == (True, "cart", "ok", 1, 2)


def test_docs_only():
    s = run(d("README.md", "-a\n+b") + d(".chloggen/x.yaml", "+c"))
    assert (s.in_scope, s.service, s.reason) == (True, None, "docs_only")


def test_empty_diff_is_docs_only():
    assert run("").reason == "docs_only"


def test_docs_ignored_next_to_code():
    assert run(EDIT_CART + d("CHANGELOG.md", "+x")).service == "cart"


def test_file_not_in_allowlist():
    s = run(d("src/cart/src/Program.cs", "-a\n+b"))
    assert (s.in_scope, s.reason) == (False, "file_not_in_scope:src/cart/src/Program.cs")


def test_multi_service():
    assert run(EDIT_CART + EDIT_CHECKOUT).reason == "multi_service"


def test_rename_across_services_is_multi_service():
    # git diff --no-renames: đổi tên = xoá ở service này + thêm ở service kia
    text = (d("src/cart/src/services/CartService.cs", "-a", "@@ -1,1 +0,0 @@")
            + d("src/checkout/main.go", "+a", "@@ -0,0 +1,1 @@"))
    assert run(text).reason == "multi_service"


def test_proto_with_own_stub():
    s = run(d("pb/demo.proto", "-a\n+b") + d("src/checkout/genproto/oteldemo/demo.pb.go", "-a\n+b\n-c\n+d"))
    assert (s.in_scope, s.service, s.n_files, s.n_lines) == (True, "checkout", 1, 2)  # stub không tính (#42)


def test_proto_without_stub():
    assert run(d("pb/demo.proto", "-a\n+b")).reason == "proto_without_stub"
    assert run(d("pb/demo.proto", "-a\n+b") + EDIT_CHECKOUT).reason == "proto_without_stub"


def test_compose_env_line_of_one_service():
    s = run(d("compose.yaml", "-      - FLAGD_HOST\n+      - FLAGD_HOST=x", "@@ -13,1 +13,1 @@"))
    assert (s.in_scope, s.service) == (True, "cart")


def test_compose_added_line_uses_previous_line():
    s = run(d("compose.yaml", "+      - NEW_VAR", "@@ -11,0 +12,1 @@"))  # chèn sau dòng 11 "environment:"
    assert s.service == "cart"


def test_compose_non_env_key_out_of_scope():
    s = run(d("compose.yaml", "-          memory: 20M\n+          memory: 40M", "@@ -10,1 +10,1 @@"))
    assert (s.in_scope, s.reason) == (False, "file_not_in_scope:compose.yaml")


def test_compose_hunk_across_two_services():
    text = (d("compose.yaml", "-      - FLAGD_HOST\n+      - FLAGD_HOST=x", "@@ -13,1 +13,1 @@")
            + "@@ -19,1 +19,1 @@\n-      - CART_ADDR\n+      - CART_ADDR=y\n")
    assert run(text).reason == "multi_service"


def test_compose_mode_only_change_falls_back_to_b0():
    # đổi quyền tệp, không đổi dòng nào: không quy được về service nào → B0 (trước đây KeyError ở svcs.pop())
    s = run("diff --git a/compose.yaml b/compose.yaml\nold mode 100644\nnew mode 100755\n")
    assert (s.in_scope, s.service, s.reason) == (False, None, "no_service")


def test_max_lines_optional():
    big = d("src/cart/src/services/CartService.cs", "\n".join(["+x"] * 30), "@@ -10,0 +11,30 @@")
    assert run(big).in_scope
    assert run(big, max_lines=10).reason == "too_large"


def test_changes_from_git_repo(tmp_path):
    g = ["git", "-C", str(tmp_path), "-c", "user.email=t@t", "-c", "user.name=t"]
    subprocess.run(g[:3] + ["init", "-q"], check=True)
    f = tmp_path / "src" / "cart" / "src" / "services" / "CartService.cs"
    f.parent.mkdir(parents=True)
    f.write_text("a\nb\nc\n")
    subprocess.run(g + ["add", "."], check=True)
    subprocess.run(g + ["commit", "-qm", "base"], check=True)
    f.write_text("a\nB\nc\n")
    subprocess.run(g + ["commit", "-qam", "head"], check=True)
    (c,) = changes(tmp_path, "HEAD~1", "HEAD")
    assert (c.path, c.added, c.removed, c.old_lines) == ("src/cart/src/services/CartService.cs", 1, 1, [2, 2])


def test_docs_case_sensitive_like_thesis():  # fnmatchcase("*.md") trùng endswith(".md") của luận văn
    assert run(d("README.MD", "-a\n+b")).reason == "file_not_in_scope:README.MD"
    assert run(d(".chloggen/a/b.yaml", "+c")).reason == "docs_only"


CFG = load("""
version: 1
mode: b1
services: {web: src/web/, api: src/api/}
source_suffixes: [.py, .png]
docs: ["*.md", "docs/*"]
files: {gen/api_pb2.py: {service: api, generated: true}}
contracts: [proto/api.proto]
tests: {list: [t1]}
""")


def _diff(*paths, body="@@ -1 +1 @@\n-a\n+b\n"):
    return parse("".join(f"diff --git a/{p} b/{p}\n--- a/{p}\n+++ b/{p}\n{body}" for p in paths))


def test_scope_cfg_docs_prefix_contract():
    assert scope(_diff("docs/x.txt", "README.md"), CFG, []).reason == "docs_only"
    assert scope(_diff("src/web/app.py"), CFG, []).service == "web"
    assert scope(_diff("src/web/Dockerfile"), CFG, []).reason == "file_not_in_scope:src/web/Dockerfile"
    assert scope(_diff("src/web/a.py", "src/api/b.py"), CFG, []).reason == "multi_service"
    assert scope(_diff("proto/api.proto"), CFG, []).reason == "proto_without_stub"
    assert scope(_diff("proto/api.proto", "gen/api_pb2.py"), CFG, []).service == "api"


def test_scope_path_with_space():  # Review Focus 3
    assert scope(_diff("src/web/my file.py"), CFG, []).service == "web"


def test_scope_binary_and_deleted():  # Review Focus 4
    binary = parse("diff --git a/src/web/i.png b/src/web/i.png\nindex 1..2 100644\nBinary files a/src/web/i.png and b/src/web/i.png differ\n")
    deleted = parse("diff --git a/src/api/old.py b/src/api/old.py\ndeleted file mode 100644\n--- a/src/api/old.py\n+++ /dev/null\n@@ -1 +0,0 @@\n-x\n")
    assert scope(binary, CFG, []).service == "web"
    assert scope(deleted, CFG, []).service == "api"
