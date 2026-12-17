# Principles behind the checks

The audit treats an AI coding agent like a fast new team member that needs guardrails: deterministic checks that catch mistakes automatically, so people review judgment rather than mechanics. Each check is tied to an established engineering idea, reframed for coding agents. Ideas are credited to their authors; wording here is our own summary.

| Principle | Source | How it applies to coding agents | Audit check |
| --- | --- | --- | --- |
| Fitness functions | Ford, Parsons and Kua, *Building Evolutionary Architectures* (evolutionaryarchitecture.com: make explicit what "fit" means, with as much automation as possible) | An architecture check is a fitness function the agent must pass, so architecture cannot quietly get worse | Deterministic architecture enforcement |
| Guided, incremental change | Ford, Parsons and Kua, *Building Evolutionary Architectures* (Thoughtworks book page: supports guided, incremental change as a first principle) | Small, verified steps keep each agent change checkable | Small-change and review discipline; context reduction |
| Architecture Decision Records | Martin Fowler, "Architecture Decision Record" (martinfowler.com/bliki/ArchitectureDecisionRecord.html); Richards and Ford, *Fundamentals of Software Architecture* | ADRs record boundaries and trade-offs so an agent does not undo a decision it cannot see | Boundary policy recorded in ADRs; specs and docs |
| Architecture characteristics and trade-offs | Richards and Ford, *Fundamentals of Software Architecture* | Decide which qualities matter (for example boundary integrity) and check them automatically | Boundary policy; architecture enforcement |
| Fitness functions for code hygiene | Ford, Parsons and Kua, *Building Evolutionary Architectures* (fitness functions can be automated checks on code metrics such as cyclomatic complexity); Martin Fowler, *Refactoring* (2nd edition), the Duplicated Code and Dead Code smells | Coding agents write code fast and rarely delete it: unused helpers, unused packages, near-copies and ever-longer functions pile up. A hygiene check in CI or a hook is a fitness function that stops the agent adding them, rather than a clean-up project later | Code hygiene guards |
| Self-testing code | Martin Fowler, "SelfTestingCode" (martinfowler.com/bliki/SelfTestingCode.html) | A test suite the agent can run gives it a bug detector and fast feedback on its own work | Tests an agent can run and must pass |
| Test pyramid | Martin Fowler, "TestPyramid" (martinfowler.com/bliki/TestPyramid.html) | Many fast low-level tests give agents quicker feedback than slow end-to-end tests | Tests (ratio of tests to code) |
| Continuous Integration | Martin Fowler, "Continuous Integration" (martinfowler.com/articles/continuousIntegration.html) | Frequent integration verified by an automated build catches agent mistakes early | Pre-commit hooks and CI gates |
| Technical debt and design stamina | Martin Fowler, "TechnicalDebtQuadrant" and "DesignStaminaHypothesis" | Neglected design slows future change; hotspots show where agent edits are riskiest | Hotspots (reported, not scored) |
| Refactoring and code smells | Martin Fowler, *Refactoring* (2nd edition) | Large, frequently changed files are where agent edits tend to break things | Hotspots; context reduction |
| Strangler Fig and Branch by Abstraction | Martin Fowler, "StranglerFigApplication" and "BranchByAbstraction" | Replace or restructure risky areas gradually, keeping the system releasable, with tests protecting each step | 30-day plan recommendations |
| Harness engineering: guides and sensors | Birgitta Böckeler (Thoughtworks), "Harness engineering for coding agent users" (martinfowler.com/articles/harness-engineering.html) | Guides steer the agent before it acts; sensors (tests, linters, fitness functions) check it afterwards. The article names an "architecture fitness harness" as fitness functions | Guidance vs enforcement split; static checks |
| Context engineering | Birgitta Böckeler (Thoughtworks), "Context Engineering for Coding Agents" (Exploring Generative AI series) | Instruction files and a codebase that is easy to read are context for the agent | Agent harness and briefs; context reduction |
| Harnessability | Böckeler, "Harness engineering for coding agent users" | Strong typing and clear module boundaries make a codebase easier to govern with agents | Strict types; architecture enforcement |

## Ports, adapters and contract tests

Consumer-owned ports, explicit dependency injection, permitted dependency directions, and contract tests that real and fake adapters must both pass are part of the ports-and-adapters (hexagonal) approach. The audit looks for these as recorded policy (ADRs) and as enforced checks (boundary tools and contract tests).

## Code hygiene guards

The point is not to hunt for dead code once. It is whether something stops an agent from adding more. A tool such as knip, vulture, jscpd or an ESLint complexity rule only counts when it runs in a pull-request check or a hook and fails the build, because a report nobody has to act on doesn't constrain an agent. This is the fitness-function idea applied to entropy: decide what "clean enough" means, then let a machine check it on every change.
