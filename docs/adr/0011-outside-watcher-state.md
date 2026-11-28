# ADR 0011: Where the outside watcher remembers the last hour

- Status: accepted
- Date: 2026-11-28
- Decided by: Claude, within the approved spec (task `watch-3` leaves it open); the owner reviews
  it at the checkpoint of `watch`

## Context

The outside watcher runs every hour in GitHub Actions (SPEC.md, "watch"). `scripts/notify.py`
sends a message only for a problem that is new or gone, so it needs the list of the last run.
A runner starts empty every time.

## Options

- **The Actions cache** (`actions/cache`): restore the newest entry by prefix, save a new one
  under the run's id. No write permission on the repository; an entry nobody reads for seven
  days is evicted, which an hourly job never lets happen.
- **A commit to a branch:** the state is visible in git, but the job needs `contents: write`,
  and a commit every hour fills the history.
- **A repository variable:** needs a token with more rights than the workflow's own.
- **An artifact of the previous run:** downloading it needs the previous run's id and the
  `actions: read` API; more code for the same result as the cache.

## Decision

The Actions cache. The job keeps `permissions: contents: read`. The key is
`watch-state-<run id>`, restored with the prefix `watch-state-`, so every run reads the
newest list and writes its own.

## Consequences

- If the cache is ever lost, the next run treats every current problem as new and tells it
  once more. Nothing is lost that matters.
- Without the secrets `TELEGRAM_TOKEN` and `TELEGRAM_CHAT` the job cannot tell, so it fails
  when a site has a problem; GitHub's mail about the failed run is the fallback (SPEC.md).
- A fork's pull request never runs this job: it only runs on a schedule and by hand, never on
  `pull_request_target` (security review, 2026-11-28).

## Sources

- https://github.com/actions/cache (v6.1.0, read on 2026-11-28)
