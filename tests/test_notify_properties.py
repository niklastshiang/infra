"""Property tests for scripts/notify.py: the split into new, gone and unchanged problems."""

import importlib.util
import tempfile
from pathlib import Path

from hypothesis import given, settings
from hypothesis import strategies as st

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("scripts.notify", ROOT / "scripts" / "notify.py")
assert _spec and _spec.loader
notify = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(notify)

problems = st.lists(st.text(min_size=1, max_size=8), unique=True, max_size=8)


def first(options):
    return options[0]


def split(known, current):
    return notify.messages("n", known, current, pick=first)


@settings(max_examples=50, deadline=None)
@given(known=problems, current=problems)
def test_new_and_gone_are_told_once_each_and_never_together(known, current):
    got = split(known, current)
    told = [p for p, _ in got]
    new = [p for p in current if p not in known]
    gone = [p for p in known if p not in current]
    assert told == new + gone  # new first, each once, in the order given
    assert not set(new) & set(gone)
    assert len(told) == len(set(told))
    for p, text in got:
        if p in new:
            assert text == f"{notify.OPENERS_NEW[0]}\nn: {p}"
        else:
            assert text == f"{notify.OPENERS_GONE[0]}\nn, wieder gut: {p}"


@settings(max_examples=50, deadline=None)
@given(current=problems, shuffled=st.randoms())
def test_an_unchanged_set_of_problems_is_told_to_nobody(current, shuffled):
    again = list(current)
    shuffled.shuffle(again)
    assert split(current, again) == []


@settings(max_examples=50, deadline=None)
@given(known=problems, current=problems)
def test_telling_everything_leads_to_the_current_problems(known, current):
    state = list(known)
    for problem, _ in split(known, current):
        if problem in current:
            state.append(problem)
        else:
            state.remove(problem)
    assert sorted(state) == sorted(current)
    assert split(state, current) == []


@settings(max_examples=50, deadline=None)
@given(saved=st.lists(st.text(max_size=12), max_size=8))
def test_a_written_state_is_read_back_unchanged(saved):
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "deep" / "state.json"
        notify.write_state(path, saved)
        assert notify.read_state(path) == saved
