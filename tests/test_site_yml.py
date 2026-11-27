"""site.yml: what the prompt returns must reach the roles of the second play."""

from pathlib import Path

import yaml

SITE = Path(__file__).resolve().parent.parent / "site.yml"


def test_every_prompted_value_is_kept_for_the_next_play():
    # A value from vars_prompt only lives for its own play (seen on 2026-11-27: the roles
    # found the password undefined). The machine test cannot see this, it passes the value
    # on the command line.
    first = yaml.safe_load(SITE.read_text())[0]
    kept = set()
    for task in first["tasks"]:
        kept |= set(task.get("ansible.builtin.set_fact", {}))
    prompted = {prompt["name"] for prompt in first["vars_prompt"]}
    assert prompted
    assert prompted <= kept
