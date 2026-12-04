"""Property tests for scripts/run_result.py: the recap round-trips, and what is a good run."""

import importlib.util
import sys
from pathlib import Path

from hypothesis import given, settings
from hypothesis import strategies as st

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location(
    "scripts.run_result", ROOT / "scripts" / "run_result.py"
)
assert _spec and _spec.loader
run_result = importlib.util.module_from_spec(_spec)
sys.modules["run_result"] = run_result  # needed for @dataclass
_spec.loader.exec_module(run_result)

counts = st.integers(min_value=0, max_value=10_000)
hosts = st.lists(
    st.builds(
        run_result.Host,
        name=st.from_regex(r"[A-Za-z0-9._-]{1,12}", fullmatch=True),
        ok=counts,
        changed=counts,
        unreachable=counts,
        failed=counts,
    ),
    min_size=1,
    max_size=5,
)


def recap(given_hosts, colour=False):
    lines = []
    for h in given_hosts:
        line = (
            f"{h.name:<20}: ok={h.ok}    changed={h.changed}    unreachable={h.unreachable}"
            f"    failed={h.failed}    skipped=0    rescued=0    ignored=0"
        )
        lines.append(f"\x1b[0;32m{line}\x1b[0m" if colour else line)
    return "PLAY RECAP ****\n" + "\n".join(lines) + "\n"


@settings(max_examples=50, deadline=None)
@given(given_hosts=hosts, colour=st.booleans())
def test_the_recap_lines_of_generated_hosts_round_trip(given_hosts, colour):
    assert run_result.parse("TASK [x] ***\n" + recap(given_hosts, colour)) == given_hosts


@settings(max_examples=50, deadline=None)
@given(given_hosts=hosts)
def test_a_run_is_good_exactly_when_every_host_ran_and_did_not_fail(given_hosts):
    ran_well = all(h.ok > 0 and not h.failed and not h.unreachable for h in given_hosts)
    assert (run_result.problems(given_hosts, second=False) == []) == ran_well


@settings(max_examples=50, deadline=None)
@given(given_hosts=hosts)
def test_a_second_run_is_good_exactly_when_it_also_changed_nothing(given_hosts):
    first_good = run_result.problems(given_hosts, second=False) == []
    changed_nothing = all(h.changed == 0 for h in given_hosts)
    assert (run_result.problems(given_hosts, second=True) == []) == (first_good and changed_nothing)


@settings(max_examples=50, deadline=None)
@given(given_hosts=hosts)
def test_a_second_run_never_has_fewer_problems_than_a_first(given_hosts):
    first = run_result.problems(given_hosts, second=False)
    second = run_result.problems(given_hosts, second=True)
    assert len(second) >= len(first)
    assert len(second) <= len(given_hosts)
