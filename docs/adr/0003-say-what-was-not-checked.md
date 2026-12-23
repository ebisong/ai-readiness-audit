# ADR 0003: Lead with the worst measured problem, and say what was not checked

Status: accepted (helper 4.1.0).

## Context
Helper 4.0.0 picked the top three risks by lowest area score. Most repositories have no architecture check and no hygiene check, so most reports opened with the same two risks. A public repository with no tests got a grade C, and its top risks never mentioned tests. "Can the app be started?" was answered "yes" when the setup files existed, although the audit never starts the app. Possible secrets were in the JSON but not in either report.

## Decision
- **Measured problems come before missing tools.** `risks.py` ranks them in a fixed order: no tests, a likely secret key in the code, no CI or tests that CI never runs, private-looking settings files, checks allowed to fail, thin tests, a large file that keeps changing, and very large commits. Missing tools fill any places left. Each area gets one place at most.
- **No tests caps the grade at D.** A test command or a CI step with no tests behind it earns no points.
- **"Not tested" is an answer.** Setup files alone never earn a "yes" for starting the app.
- **CI runs tests only when a command does.** Job names, comments and printed text don't count.
- **Both reports list possible secrets** by path and line. "Likely" means a known key format or a private-looking file in product code. Docs, samples, tests, placeholders and browser-public settings are "worth a look". Values are never written to the JSON or the reports.

## Consequences
Reports name files and numbers from the repository they describe. Detection still works on patterns, so a likely secret needs a person to confirm it. Fixtures `f7-no-tests` and `f8-secrets-hotspot` pin these rules.
