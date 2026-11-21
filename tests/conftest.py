import subprocess

import pytest


def git(repo, *a):
    return subprocess.run(["git", "-C", str(repo), *a], check=True, capture_output=True, text=True).stdout.strip()


class Repo(str):
    """Đường dẫn repo (dùng như str) có thêm .commit. Path có __slots__ nên không gán thuộc tính được."""


@pytest.fixture
def repo(tmp_path):
    (tmp_path / "r").mkdir()
    r = Repo(tmp_path / "r")
    git(r, "init", "-q", "-b", "main")
    git(r, "config", "user.email", "t@t")
    git(r, "config", "user.name", "t")

    def commit(files, msg="c"):
        for p, txt in files.items():
            f = tmp_path / "r" / p
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(txt, encoding="utf-8")
        git(r, "add", "-A")
        git(r, "commit", "-qm", msg)
        return git(r, "rev-parse", "HEAD")
    r.commit = commit
    return r
