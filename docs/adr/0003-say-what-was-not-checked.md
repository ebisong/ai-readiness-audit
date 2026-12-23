# ADR 0003: Lead with the worst measured problem, and say what was not checked

Status: accepted (helper 4.1.0).

## Context
Helper 4.0.0 picked the top three risks by lowest area score. Most repositories have no architecture check and no hygiene check, so most reports opened with the same two risks. A public repository with no tests got a grade C, and its top risks never mentioned tests. "Can the app be started?" was answered "yes" when the setup files existed, although the audit never starts the app. Possible secrets were in the JSON but not in either report.

## Decision
- **Measured problems come before missing tools.** `risks.py` ranks them in a fixed order: no tests, a likely secret key in the code, no CI or tests that CI never runs, private-looking settings files, checks allowed to fail, thin tests, a large file that keeps changing, and very large commits. Missing tools fill any places left. Each area gets one place at most.
- **No tests caps the grade at D.** A test command or a CI step with no tests behind it earns no points.
- **"Not tested" is an answer.** Setup files alone never earn a "yes" for starting the app.
- **CI runs tests only when a command does.** `cicommands.py` reads the commands out of each CI file, `shell.py` splits them the way a shell would, and `citests.py` follows them into package scripts, make targets, local actions and repository files. Job names, comments, printed text and package installs don't count. A script named "test" that only prints a message doesn't count either.
- **Tests inside source files count.** Rust test modules and in-source Vitest blocks are counted as tests, and their lines are not counted as product code.
- **Both reports list possible secrets** by path and line. "Likely" means a known key format or a private-looking file in product code. Docs, samples, tests, placeholders, browser-public settings, local database passwords and secret files that hold only templates are "worth a look". A Google key in a browser setting is public by design; other key formats never are. Values are never written to the JSON or the reports.

## Consequences
Reports name files and numbers from the repository they describe. Detection still works on patterns, so a likely secret needs a person to confirm it. A CI command the audit can't follow, such as one built at run time, is reported as not running tests. Command length, nesting and count are limited per CI file, so an odd repository can't hang the audit. Fixtures `f7-no-tests`, `f8-secrets-hotspot`, `f9-inline-tests` and `f10-no-tests-capped` pin these rules, and `tests/test_ci_tests_detection.py` lists the commands.
