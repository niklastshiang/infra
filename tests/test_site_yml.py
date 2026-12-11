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


ROLES = Path(__file__).resolve().parent.parent / "roles"


def _taaada_file(*parts):
    return ROLES.joinpath("taaada", *parts).read_text()


def test_taaada_comes_after_the_watcher_and_before_the_audit():
    # The role needs the base and the hardening (its files must pass their values) and the
    # audit has to see what it installed.
    second = yaml.safe_load(SITE.read_text())[1]
    names = [role["role"] if isinstance(role, dict) else role for role in second["roles"]]
    assert "taaada" in names
    assert names.index("watch") < names.index("taaada") < names.index("audit")


def test_taaada_is_off_by_default_and_pins_release_2():
    defaults = yaml.safe_load(_taaada_file("defaults", "main.yml"))
    assert defaults["taaada_enabled"] is False
    assert defaults["taaada_release"] == "2"
    assert len(defaults["taaada_wheel_sha256"]) == 64
    assert len(defaults["taaada_requirements_sha256"]) == 64
    assert defaults["taaada_channel"] == "@tshia_ng"


def _taaada_tasks():
    return yaml.safe_load(_taaada_file("tasks", "main.yml"))


def test_taaada_tasks_that_hold_a_secret_log_nothing():
    for task in _taaada_tasks():
        text = yaml.safe_dump(task)
        if "ansible.builtin.debug" in task:
            continue
        if "taaada_telegram_token" in text or "include_vars" in text:
            assert task.get("no_log") is True, task["name"]


def test_taaada_refuses_a_secrets_file_others_can_read():
    text = _taaada_file("tasks", "main.yml")
    assert "['0600', '0400']" in text


def test_taaada_downloads_are_checked_before_anything_is_installed():
    tasks = _taaada_tasks()
    modules = [next(key for key in task if key.startswith("ansible.builtin.")) for task in tasks]
    downloads = [i for i, task in enumerate(tasks) if "ansible.builtin.get_url" in task]
    assert len(downloads) == 1
    get_url = tasks[downloads[0]]["ansible.builtin.get_url"]
    assert get_url["checksum"] == "sha256:{{ item.sha256 }}"
    assert {item["sha256"] for item in tasks[downloads[0]]["loop"]} == {
        "{{ taaada_wheel_sha256 }}",
        "{{ taaada_requirements_sha256 }}",
    }
    installs = [i for i, module in enumerate(modules) if module.endswith(("dnf", "pip", "user"))]
    assert max(downloads) < min(installs)


def test_taaada_env_file_is_for_root_only():
    copies = [
        task["ansible.builtin.copy"] for task in _taaada_tasks() if "ansible.builtin.copy" in task
    ]
    env = [copy for copy in copies if copy["dest"] == "{{ taaada_env_file }}"]
    assert len(env) == 1
    assert (env[0]["owner"], env[0]["group"], env[0]["mode"]) == ("root", "root", "0600")


def test_taaada_service_keeps_to_its_limits():
    unit = _taaada_file("templates", "taaada.service.j2")
    for line in [
        "User={{ taaada_user }}",
        "Group={{ taaada_user }}",
        "ExecStart={{ taaada_dir }}/current/bin/taaada relay\n",
        "EnvironmentFile={{ taaada_env_file }}",
        "ConditionPathExists={{ taaada_env_file }}",
        "After=network-online.target",
        "Wants=network-online.target",
        "{% include 'taaada-sandbox.conf.j2' %}",
        "Restart=on-failure",
        "RestartSec=30",
        "TimeoutStopSec=90",
        "StateDirectory=taaada",
        "StateDirectoryMode=0700",
    ]:
        assert line in unit
    sandbox = _taaada_file("templates", "taaada-sandbox.conf.j2")
    for line in [
        "ProtectSystem=strict",
        "NoNewPrivileges=yes",
        "CapabilityBoundingSet=\n",
        "RestrictAddressFamilies=AF_INET AF_INET6 AF_UNIX",
        "SystemCallFilter=@system-service",
        "UMask=0077",
        "MemoryMax=256M",
    ]:
        assert line in sandbox
    dry = _taaada_file("templates", "taaada-dry-run.service.j2")
    assert "Type=oneshot" in dry
    assert "taaada relay --dry-run" in dry
    assert "{% include 'taaada-sandbox.conf.j2' %}" in dry
    assert "[Install]" not in dry
