"""The version is an integer and the same everywhere it appears (CONSTRAINTS.md, "Version")."""

import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_the_version_is_a_release_number_and_the_same_everywhere():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
    lock = tomllib.loads((ROOT / "uv.lock").read_text())
    locked = [p["version"] for p in lock["package"] if p["name"] == project["name"]]

    assert project["version"].isdigit()
    assert locked == [project["version"]]
