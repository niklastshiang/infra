"""Property tests for the pure functions of scripts/site_check.py (no network, no server)."""

import importlib.util
import sys
from pathlib import Path

from hypothesis import given, settings
from hypothesis import strategies as st

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location(
    "scripts.site_check_properties", ROOT / "scripts" / "site_check.py"
)
assert _spec and _spec.loader
site_check = importlib.util.module_from_spec(_spec)
sys.modules["site_check_properties"] = site_check  # needed for @dataclass
_spec.loader.exec_module(site_check)

SEGMENT = st.text(alphabet="abcdefghijklmnopqrstuvwxyz0123456789-_.", min_size=1, max_size=8)
OWN_PATH = st.lists(SEGMENT, min_size=0, max_size=3).map(lambda parts: "/" + "/".join(parts))
SOURCE = st.sampled_from(
    ["'none'", "'self'", "'NONE'", "'Self'", "'unsafe-inline'", "'unsafe-eval'", "*", "data:",
     "https://cdn.test", "blob:"]
)  # fmt: skip
SETTINGS = settings(max_examples=50, deadline=None)


@SETTINGS
@given(st.lists(OWN_PATH, max_size=5), st.sampled_from(["href", "src", "srcset"]))
def test_every_own_path_in_an_attribute_is_found(paths, attribute):
    html = "".join(f'<x {attribute}="{path}">' for path in paths).encode()
    assert site_check.linked_paths(html) == set(paths)


@SETTINGS
@given(OWN_PATH, st.sampled_from(["#top", "?a=1", "?a=1#top", ""]))
def test_a_query_and_a_fragment_are_not_part_of_the_path(path, tail):
    assert site_check.linked_paths(f'<a href="{path}{tail}">'.encode()) == {path}


@SETTINGS
@given(SEGMENT, OWN_PATH, st.sampled_from(["https://", "http://", "//", "mailto:", ""]))
def test_paths_that_leave_the_site_are_not_found(host, path, prefix):
    target = f"{prefix}{host}{path}" if prefix else f"{host}{path}"
    assert site_check.linked_paths(f'<a href="{target}">'.encode()) == set()


@SETTINGS
@given(st.binary(max_size=200))
def test_every_found_path_is_a_clean_own_path(html):
    for path in site_check.linked_paths(html):
        assert path.startswith("/") and not path.startswith("//")
        assert not any(c in path for c in "#? \t\r\n\"'>,")


@SETTINGS
@given(
    st.lists(SOURCE, max_size=6),
    st.sampled_from(["script-src", "script-src-elem", "script-src-attr"]),
)
def test_script_problems_name_exactly_the_sources_beyond_none_and_self(sources, directive):
    policy = f"default-src 'none'; {directive} {' '.join(sources)}"
    wanted = [f"{directive} allows {s}" for s in sources if s.lower() not in ("'none'", "'self'")]
    assert site_check.script_problems(policy) == wanted


@SETTINGS
@given(st.lists(SOURCE, max_size=6))
def test_default_src_counts_only_without_a_script_src(sources):
    joined = " ".join(sources)
    beyond = [s for s in sources if s.lower() not in ("'none'", "'self'")]
    assert site_check.script_problems(f"default-src {joined}") == [
        f"default-src allows {s}" for s in beyond
    ]
    assert site_check.script_problems(f"default-src {joined}; script-src 'self'") == []


@SETTINGS
@given(st.lists(SOURCE, min_size=1, max_size=4), st.lists(SOURCE, min_size=1, max_size=4))
def test_the_first_of_two_equal_directives_wins(first, second):
    policy = f"script-src {' '.join(first)}; SCRIPT-SRC {' '.join(second)}"
    assert site_check.script_problems(policy) == site_check.script_problems(
        f"script-src {' '.join(first)}"
    )


@SETTINGS
@given(st.text(alphabet="abcdefghijklmnopqrstuvwxyz-'*: ", max_size=60))
def test_a_policy_with_neither_script_src_nor_default_src_is_one_problem(rest):
    policy = f"img-src {rest.replace(';', '')}"
    assert site_check.script_problems(policy) == [
        "the policy has neither default-src nor script-src, so any script may run"
    ]


@SETTINGS
@given(st.integers(min_value=0, max_value=10**9), st.sampled_from(["public, ", "", "private, "]))
def test_max_age_reads_the_number(seconds, before):
    assert site_check.max_age(f"{before}max-age={seconds}, immutable") == seconds


@SETTINGS
@given(st.text(alphabet="abcdefgh ,=-", max_size=30))
def test_max_age_is_none_without_the_directive(text):
    assert site_check.max_age(text) is None


@SETTINGS
@given(st.lists(OWN_PATH, min_size=1, max_size=4), st.sampled_from([",", ", ", " ,", ",  "]))
def test_every_candidate_of_a_srcset_is_found_however_it_is_separated(paths, separator):
    srcset = separator.join(f"{path} 2x" for path in paths)
    assert site_check.linked_paths(f'<img srcset="{srcset},">'.encode()) == set(paths)
