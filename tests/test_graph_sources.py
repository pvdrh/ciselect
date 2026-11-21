import pytest

from ciselect.graph import GraphError, edges_at

K8S = """apiVersion: apps/v1
kind: Deployment
metadata: {name: web}
spec: {template: {spec: {containers: [{name: c, env: [{name: API, value: "http://api:8080"}]}]}}}
---
apiVersion: apps/v1
kind: Deployment
metadata: {name: api}
spec: {template: {spec: {containers: [{name: c}]}}}
"""
COMPOSE = "services:\n  web:\n    build: .\n    environment:\n      - API_ADDR=${API_ADDR}\n  api:\n    build: .\n"


def test_k8s_compose_edges(repo):
    ref = repo.commit({"k8s/all.yaml": K8S, "compose.yaml": COMPOSE, ".env": "API_ADDR=api:9000\n"})
    assert edges_at(repo, ref, {"k8s": "k8s"}) == {("web", "api")}
    assert edges_at(repo, ref, {"compose": "compose.yaml", "env_file": ".env"}) == {("web", "api")}
    assert edges_at(repo, ref, {"edges": [["a", "b"]]}) == {("a", "b")}


def test_render_reads_base_worktree(repo):
    base = repo.commit({"k8s/all.yaml": K8S})
    repo.commit({"k8s/all.yaml": "kind: ConfigMap\nmetadata: {name: x}\n"})
    assert edges_at(repo, base, {"render": "cat k8s/all.yaml"}) == {("web", "api")}


def test_render_failure_and_empty(repo):  # Review Focus 5
    ref = repo.commit({"a.txt": "x"})
    with pytest.raises(GraphError, match="render"):
        edges_at(repo, ref, {"render": "exit 3"})
    with pytest.raises(GraphError, match="rỗng"):
        edges_at(repo, ref, {"render": "true"})


def test_read_errors_become_graph_error(repo):
    ref = repo.commit({"a.txt": "x"})
    for g in ({"compose": "nope.yaml"}, {"k8s": "nodir"}, {"render": 'echo a: [b'}):
        with pytest.raises(GraphError, match="đồ thị"):
            edges_at(repo, ref, g)


def test_ls_non_ascii_path(repo):
    from ciselect.diff import ls
    ref = repo.commit({"e2e/tệp.js": "x"})
    assert ls(repo, ref, "e2e", recursive=True) == ["e2e/tệp.js"]
