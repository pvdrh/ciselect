import pytest

from ciselect.config import ConfigError, load

BASE = """
version: 1
mode: b1
services: {web: src/web/, api: [src/api/, proto/api/]}
tests: {glob: "e2e/*.js", touches: {e2e/a.js: [web], e2e/b.js: "*"}}
"""


def test_minimal_ok():
    c = load(BASE)
    assert c.services == {"web": ["src/web/"], "api": ["src/api/", "proto/api/"]}
    assert c.docs == ("*.md",) and c.touches == {"e2e/a.js": {"web"}, "e2e/b.js": "*"}
    assert c.k == 1 and c.direction == "undirected" and c.graph is None


@pytest.mark.parametrize("text,msg", [
    ("", "mapping"),
    (BASE + "extra: 1\n", "khoá lạ: extra"),
    (BASE.replace("version: 1", "version: 2"), "version"),
    (BASE.replace("mode: b1", "mode: lgbm"), "mode"),
    (BASE.replace("[web]", "[webb]"), "service lạ: webb"),
    (BASE.replace('glob: "e2e/*.js", ', ""), "đúng một trong glob, list"),
    (BASE.replace("mode: b1", "mode: b2"), "cần graph"),
    (BASE.replace("e2e/a.js:", "e2e/a b.js:"), "dấu cách hoặc dấu phẩy"),
    (BASE.replace("e2e/a.js:", '"a\\nb":'), "dấu cách hoặc dấu phẩy"),
    (BASE + "graph: {k8s: k/, edges: []}\n", "đúng một trong"),
    (BASE + "b2: {direction: up}\n", "direction"),
    ("version: 1\nmode: b1\nservices: {a: x/, b: x/}\ntests: {list: [t]}\n", "trùng tiền tố"),
    (BASE.replace('glob: "e2e/*.js"', 'root: e2e, glob: "*.js"'), "tests.root phải kết thúc bằng /"),
    (BASE.replace('glob: "e2e/*.js"', 'root: null, glob: "*.js"'), "tests.root"),
    (BASE.replace('glob: "e2e/*.js"', 'root: 0, glob: "*.js"'), "tests.root"),
    (BASE.replace('glob: "e2e/*.js"', 'root: false, glob: "*.js"'), "tests.root"),
    (BASE.replace("{web:", "{5:"), "tên service"),
    (BASE.replace("{web:", "{on:"), "tên service"),
])
def test_errors(text, msg):
    with pytest.raises(ConfigError, match=msg):
        load(text)


def test_prefix_needs_slash():  # Review Focus 1
    with pytest.raises(ConfigError, match="kết thúc bằng /"):
        load(BASE.replace("src/web/", "src/web"))


def test_files_short_and_long_form():
    c = load(BASE + "files: {pb/x_pb2.py: {service: api, generated: true}, Makefile.web: web}\n")
    assert c.files == {"pb/x_pb2.py": {"service": "api", "generated": True},
                       "Makefile.web": {"service": "web", "generated": False}}


# Review toàn nhánh, Important 1: sai kiểu phải là ConfigError để config_invalid_base có tác dụng
@pytest.mark.parametrize("text,msg", [
    (BASE.replace("[web]", ""), "kiểu giá trị sai"),                       # touches: {e2e/a.js: } → null
    (BASE + "docs:\n", "kiểu giá trị sai"),
    (BASE + "contracts:\n", "kiểu giá trị sai"),
    (BASE + "source_suffixes:\n", "kiểu giá trị sai"),
    (BASE + "docs: [5]\n", "kiểu giá trị sai"),                             # nạp được thì mọi PR sập ở fnmatchcase
    (BASE + "files: {x: {generated: true}}\n", "kiểu giá trị sai"),
    (BASE.replace("web: src/web/", "web: 5"), "kiểu giá trị sai"),
    (BASE.replace("[src/api/, proto/api/]", "[src/api/, 5]"), "kiểu giá trị sai"),
    (BASE + 'max_lines: "100"\n', "max_lines phải là số nguyên"),
    (BASE + "max_lines: true\n", "max_lines phải là số nguyên"),
    (BASE + 'b2: {k: "2"}\n', "b2.k phải là số nguyên"),
    (BASE + "compose_env: 5\n", "compose_env phải là đường dẫn"),
    (BASE.replace(BASE.splitlines()[4], "tests: 5"), "^tests phải là một mapping"),
])
def test_type_errors(text, msg):
    with pytest.raises(ConfigError, match=msg):
        load(text)


def test_typed_fields_accept_int_str_null():
    c = load(BASE + "max_lines: 100\nb2: {k: null}\ncompose_env: compose.yaml\n")
    assert c.max_lines == 100 and c.k is None and c.compose_env == "compose.yaml"
