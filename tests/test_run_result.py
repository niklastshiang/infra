"""Tests for scripts/run_result.py: what counts as a good first and a good second run."""

import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location(
    "scripts.run_result", ROOT / "scripts" / "run_result.py"
)
assert _spec and _spec.loader
run_result = importlib.util.module_from_spec(_spec)
sys.modules["run_result"] = run_result  # needed for @dataclass
_spec.loader.exec_module(run_result)

RECAP = "PLAY RECAP *********************************************************************\n"


def log(*hosts: str) -> str:
    return "TASK [x] ***\nok: [vm]\n\n" + RECAP + "\n".join(hosts) + "\n"


def host(name="vm", ok=3, changed=0, unreachable=0, failed=0) -> str:
    return (
        f"{name}                   : ok={ok}    changed={changed}    unreachable={unreachable}"
        f"    failed={failed}    skipped=0    rescued=0    ignored=0"
    )


def test_the_recap_is_read_per_host():
    hosts = run_result.parse(log(host("a", ok=5, changed=2), host("b", failed=1)))
    assert [(h.name, h.ok, h.changed, h.failed) for h in hosts] == [("a", 5, 2, 0), ("b", 3, 0, 1)]


def test_a_coloured_recap_is_read_too():
    coloured = "\x1b[0;32mvm\x1b[0m : \x1b[0;32mok=1\x1b[0m changed=0 unreachable=0 failed=0"
    assert [h.name for h in run_result.parse(RECAP + coloured + "\n")] == ["vm"]


def test_a_first_run_may_change_things():
    assert run_result.problems(run_result.parse(log(host(changed=7))), second=False) == []


def test_a_second_run_must_change_nothing():
    found = run_result.problems(run_result.parse(log(host(changed=1))), second=True)
    assert found == ["vm: the second run changed 1 thing(s); it must change nothing"]


def test_a_second_run_without_changes_is_good():
    assert run_result.problems(run_result.parse(log(host())), second=True) == []


@pytest.mark.parametrize("second", [False, True])
def test_a_failed_task_is_a_problem(second):
    found = run_result.problems(run_result.parse(log(host(failed=2))), second=second)
    assert found == ["vm: 2 task(s) failed"]


def test_an_unreachable_host_is_a_problem():
    found = run_result.problems(run_result.parse(log(host(unreachable=1))), second=False)
    assert found == ["vm: the host was not reachable"]


def test_a_run_without_any_host_is_a_problem():
    text = "PLAY [Set up the web servers] ***\nskipping: no hosts matched\n\n" + RECAP
    assert run_result.problems(run_result.parse(text), second=False) == [
        "no host in the recap: the run did nothing"
    ]


def test_a_host_that_ran_no_task_is_a_problem():
    found = run_result.problems(run_result.parse(log(host(ok=0))), second=False)
    assert found == ["vm: no task ran"]


def run_main(monkeypatch, *args: str) -> int:
    monkeypatch.setattr(sys, "argv", ["run_result.py", *args])
    with pytest.raises(SystemExit) as exit_info:
        run_result.main()
    return exit_info.value.code


def test_the_command_passes_a_good_second_run(tmp_path, monkeypatch, capsys):
    path = tmp_path / "second.log"
    path.write_text(log(host()))
    assert run_main(monkeypatch, "--second", str(path)) == 0
    assert "vm: ok=3 changed=0" in capsys.readouterr().out


def test_the_command_fails_a_second_run_that_changed(tmp_path, monkeypatch, capsys):
    path = tmp_path / "second.log"
    path.write_text(log(host(changed=1)))
    assert run_main(monkeypatch, "--second", str(path)) == 1
    assert "must change nothing" in capsys.readouterr().err


def test_the_command_passes_a_first_run_that_changed(tmp_path, monkeypatch):
    path = tmp_path / "first.log"
    path.write_text(log(host(changed=4)))
    assert run_main(monkeypatch, "--first", str(path)) == 0


def test_the_command_needs_to_know_which_run_it_reads(tmp_path, monkeypatch):
    path = tmp_path / "x.log"
    path.write_text(log(host()))
    assert run_main(monkeypatch, str(path)) == 2


def test_only_the_last_recap_counts_and_what_is_before_it_is_ignored():
    text = (
        host("old", ok=1, failed=1) + "\n"
        + RECAP + host("first") + "\n\n"
        + "TASK [again] ***\n"
        + RECAP + host("last", ok=9) + "\n"
    )  # fmt: skip
    assert [(h.name, h.ok) for h in run_result.parse(text)] == [("last", 9)]


def test_the_command_reads_a_log_with_bytes_that_are_not_utf8(tmp_path, monkeypatch, capsys):
    path = tmp_path / "second.log"
    path.write_bytes(b"TASK [caf\xe9] ***\n\xff\n" + (RECAP + host()).encode() + b"\n")
    assert run_main(monkeypatch, "--second", str(path)) == 0
    assert "vm: ok=3 changed=0" in capsys.readouterr().out
