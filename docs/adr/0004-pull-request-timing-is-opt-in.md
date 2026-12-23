# ADR 0004: Pull request timing is opt-in, read from a file, and never scored

Status: accepted (helper 4.2.0).

## Context
The audit promises to show why shipping hasn't sped up, but it only looked at the repository's setup. Where a change waits is recorded on GitHub, not in git. The audit also promises that nothing is sent anywhere, and `tools/arch_check.py` fails the build if a script touches the network.

## Decision
- **The scripts stay offline.** Claude runs one read-only `gh` query, only after the user says yes, and saves the answer to a file. `flow.py` reads that file. The network check is unchanged.
- **Ask for as little as possible.** `scripts/pr_timing.graphql` asks for times, sizes and check results. It asks for no code, titles, comments, paths, people's names or emails, and a test holds the list of approved fields. GitHub's opaque account id, or an app's login, is read to tell an author from a reviewer and is not written to the JSON.
- **It never changes a score.** The score has to be the same with and without the file.
- **One hold-up, one fix.** `hold_up.py` picks the largest share of time and gives a fixed answer from `fix_library_flow.py`. `rubric.md` lists the two exceptions.
- **30 pull requests.** Larger requests failed with a 502 on a busy repository.

## Consequences
The split is an estimate. Hours are clock hours. Check time covers the last commit only, so repeated slow checks show up as rework or review. Checks reported through GitHub's older status API carry no times here, so the report says how many pull requests had them. A review done outside GitHub looks like waiting to merge. The cutoffs are listed in `rubric.md` and are a judgment.
