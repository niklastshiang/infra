# ADR 0012: Coverage 85 %, and mutation testing beside it

- Status: accepted; changes the number of [ADR 0007](0007-checks.md)
- Date: 2026-12-04
- Decided by: owner

## Context

[ADR 0007](0007-checks.md) set 95 % line coverage for the Python in `scripts/`. The owner asked
on 2026-12-04 for a threshold that leaves out needless tests, and for mutation testing and
property-based testing in every project.

A first mutation run on 2026-12-04 (mutmut 3.10.0, the five scripts that count for coverage)
showed what the coverage number does not:

| | |
|---|---|
| Line and branch coverage | 98 % |
| Mutants | 2369 |
| Killed by the tests | 1978 (83.5 %) |
| Survived | 385, and 6 that ran into the time limit |

About 240 of the survivors change only a help text, the wording of a message or the spelling of
an encoding; no test is worth writing for them. About 150 change logic that the tests run but
do not check, among them the floor guard's own count of removed assertions. So a line that is
covered is not a line that is checked, and the last points of coverage are the dearest ones.

## Options

Put to the owner on 2026-12-04:

- **Keep 95 %.** Every error path keeps a test of its own, whether or not it checks anything.
- **90 % lines, branch coverage measured as well.** The first proposal, before the mutation run.
- **85 % lines, as a net against a script without tests; mutation testing carries the weight.**
  The recommendation after the run. Below 80 % a whole script could lose its tests unnoticed.

Whether the mutation score blocks was asked as well. The raw score counts the 240 survivors
nobody wants to kill, and the first run took about 25 minutes.

## Decision

"Passt für mich": 85 % line coverage.

The mutation run blocks as well, decided the same day once the survivors of the first run were
worked through and the run took two minutes: "Mutationslauf aufnehmen". The proposal put to
the owner was the tier `full`, blocking below 95 %.

## Consequences

- `CONSTRAINTS.md`, `SPEC.md`, `README.md` and `scripts/check.sh` say 85 instead of 95. The
  floor guard reports this as a loosened threshold, which it is: the commit that lowers the
  number is made with the owner's word, and the guard's finding is named in its message.
- hypothesis 6.170.28 and mutmut 3.10.0 are development dependencies (newest stable releases on
  2026-12-04, as resolved by uv from PyPI).
- `uv run --locked mutmut run` is the mutation run; `[tool.mutmut]` in `pyproject.toml`
  configures it. `scripts/check.sh full` runs it and then `scripts/mutation_gate.py --min 95`,
  which counts a mutant as caught when a test fails on it or the tests run into the time
  limit. At about two minutes it is too slow for `task`.
- The number has little room: 95.4 % on 2026-12-04 (2354 of 2468 mutants, the gate's own
  script included). A new script with a command line brings about a dozen mutants of its help
  texts; they are caught by one test of its `--help` output, as for the gate itself.
- The tests' stand-in servers poll every 0.01 s instead of every 0.5 s, the time `shutdown()`
  waits for. The suite went from 53 s to 6 s, the mutation run from 25 minutes to 2.
- The tests load each script under the module name `scripts.<name>`, the name mutmut derives
  from the file's path; with another name it cannot tell which test reaches which function.
- No test is deleted by this decision. Which tests kill nothing that another test does not
  kill is not measured yet; deleting one is its own change, with its reason in the commit
  message (`CONSTRAINTS.md`, floor).
- Tests written from the survivors, and property-based tests where a script has a real
  invariant, come with this decision: 335 tests instead of 186, 24 of them properties. The
  second run on 2026-12-04 killed 2251 of the 2369 mutants (95.0 %); 112 survived and 6 ran
  into the time limit. The survivors left change a help text, a message, a timeout or an
  encoding's spelling, or behave like the original.

## Sources

- The mutation run of 2026-12-04 on the owner's computer, commit `7171452`.
- mutmut 3.10.0 and hypothesis 6.170.28 on PyPI (resolved on 2026-12-04).
