# ADR 0001: The scripts measure and score; Claude only explains

Status: accepted (helper 3.0.0, extended in 4.0.0).

## Context
An audit that asks a language model to judge a codebase gives different answers on different runs, and can invent findings. The audit's own thesis is that rules which matter should be checked by deterministic tools.

## Decision
- `collect_stats.py` measures the repository and computes every score. `render_report.py` turns that JSON into the HTML and Markdown reports.
- Claude reads the JSON, explains it in plain words and cites the JSON field for each claim. Its notes go in an optional explanations file and are always labelled as Claude's.
- Anything the scripts can't see (branch protection, whether tests pass) is reported as "not measured".
- Fixes come from a fixed library keyed by check id, so the same failed check always gets the same fix.
- The audit is read-only and its scripts never use the network (ADR 0004 adds one opt-in query that Claude runs). The other optional extra (running a locally installed knip) needs the user's permission and never installs anything.

## Consequences
Two runs on the same commit give identical JSON (apart from the run timestamp) and byte-identical reports. Regression fixtures can assert exact scores. New behaviour needs code and a fixture, not a prompt change.
