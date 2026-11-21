from pathlib import Path

import yaml

ROOT = Path(__file__).parents[1]


def test_template_job():
    t = yaml.safe_load((ROOT / "ciselect.gitlab-ci.yml").read_text(encoding="utf-8"))
    j = t["ciselect"]
    assert j["stage"] == ".pre" and j["variables"]["GIT_DEPTH"] == "0"
    assert j["artifacts"]["reports"]["dotenv"] == "ciselect.env"
    assert "ciselect-tests.txt" in j["artifacts"]["paths"]
    assert j["rules"] == [{"when": "on_success"}]            # có mặt cả ở pipeline MR và tag
    assert not any("| tee" in line for line in j["script"])  # không che mã thoát


def test_example_skips_in_script():
    e = yaml.safe_load((ROOT / "examples" / "gitlab" / ".gitlab-ci.yml").read_text(encoding="utf-8"))
    assert "CISELECT_E2E" in "\n".join(e["e2e"]["script"]) and e["e2e"]["needs"][0]["job"] == "ciselect"
    assert all(e[j]["rules"] == [{"when": "on_success"}] for j in ("build", "e2e"))
