"""ai-readiness-audit helper: ready-to-paste fixes for architecture enforcement, proof the guard works and code hygiene guards, keyed by check id.

Each entry has a title and either one "any" variant or per-ecosystem variants ("js", "python", "go").
A variant is (file, language, snippet).
"""

from .fix_snippets import STOP_HOOK, WF

FIXES_ARCH = {
    "arch.check_exists": {
        "title": "Add a deterministic boundary check",
        "js": (
            ".dependency-cruiser.cjs",
            "js",
            """
// npm i -D dependency-cruiser   then add  "arch": "depcruise src --config .dependency-cruiser.cjs"  to package.json scripts
module.exports = {
  forbidden: [
    { name: "no-circular", severity: "error", from: {}, to: { circular: true } },
    { name: "core-does-not-import-adapters", severity: "error",
      from: { path: "^src/core" }, to: { path: "^src/(adapters|db|http|infra)" } },
    { name: "no-reaching-into-internals", severity: "error",
      from: {}, to: { path: "^src/[^/]+/internal/", pathNot: "^src/([^/]+)/" } },
  ],
  options: { doNotFollow: { path: "node_modules" }, tsConfig: { fileName: "tsconfig.json" } },
};
""",
        ),
        "python": (
            ".importlinter",
            "ini",
            """
# pip install import-linter   then run:  lint-imports
[importlinter]
root_package = myapp

[importlinter:contract:layers]
name = Layers only depend downward
type = layers
layers =
    myapp.api
    myapp.services
    myapp.domain
""",
        ),
        "go": (
            ".golangci.yml",
            "yaml",
            """
linters:
  enable: [depguard]
linters-settings:
  depguard:
    rules:
      core:
        files: ["**/internal/core/**"]
        deny:
          - pkg: "example.com/app/internal/adapters"
            desc: "core must not import adapters"
""",
        ),
    },
    "arch.in_ci": {
        "title": "Run the boundary check on every pull request",
        "js": (WF, "yaml", "      - run: npm run arch\n"),
        "python": (WF, "yaml", "      - run: lint-imports\n"),
        "go": (WF, "yaml", "      - uses: golangci/golangci-lint-action@v6\n"),
    },
    "arch.in_local_gate": {
        "title": "Give the agent the boundary check before it finishes",
        "any": (".claude/settings.json", "json", STOP_HOOK.replace("npm run check", "npm run arch")),
    },
    "arch.contract_tests": {
        "title": "One contract test suite for the real and the fake adapter",
        "js": (
            "test/contracts/storage.contract.ts",
            "ts",
            """
import { describe, expect, it } from "vitest";

export function storageContract(name: string, make: () => Promise<Storage>) {
  describe(name + " meets the Storage contract", () => {
    it("returns what was saved", async () => {
      const s = await make();
      await s.put("k", "v");
      expect(await s.get("k")).toBe("v");
    });
    it("returns undefined for a missing key", async () => {
      expect(await (await make()).get("missing")).toBeUndefined();
    });
  });
}
// storage.fake.test.ts:  storageContract("FakeStorage", async () => new FakeStorage());
// storage.real.test.ts:  storageContract("SqlStorage", async () => new SqlStorage(testDb()));
""",
        ),
        "any": (
            "Claude prompt",
            "text",
            """
For each external adapter (database, HTTP client, queue), write one shared contract test suite and run it
against both the real adapter and the fake used in tests. Report any case where they disagree.
""",
        ),
    },
    "proof.tests_of_checks": {
        "title": "Test that the boundary check fails when it should",
        "js": (
            "test/arch-check.test.ts",
            "ts",
            """
import { execFileSync } from "node:child_process";
import { expect, it } from "vitest";

it("boundary check fails on a planted forbidden import", () => {
  expect(() =>
    execFileSync("npx", ["depcruise", "test/fixtures/arch-violation", "--config", ".dependency-cruiser.cjs"], { stdio: "pipe" }),
  ).toThrow();
});
""",
        ),
        "any": (
            "tests/test_arch_check.py",
            "python",
            """
import subprocess

def test_boundary_check_fails_on_planted_violation():
    r = subprocess.run(["lint-imports", "--config", "tests/fixtures/arch-violation/.importlinter"])
    assert r.returncode != 0
""",
        ),
    },
    "proof.planted_violations": {
        "title": "Plant a violation the check must catch",
        "any": (
            "test/fixtures/arch-violation/src/core/order.ts",
            "ts",
            """
// Planted violation: core imports an adapter directly. The boundary check must fail on this file.
import { db } from "../adapters/db";

export const loadOrder = (id: string) => db.query("select * from orders where id = $1", [id]);
""",
        ),
    },
    "hygiene.tool": {
        "title": "Add a dead-code and unused-dependency check",
        "js": (
            "knip.json",
            "json",
            """
{
  "$schema": "https://unpkg.com/knip@5/schema.json",
  "entry": ["src/index.ts"],
  "project": ["src/**/*.ts"]
}
// npm i -D knip   then add  "knip": "knip"  to package.json scripts
""",
        ),
        "python": (
            "pyproject.toml",
            "toml",
            """
# pip install vulture deptry
[tool.vulture]
paths = ["src"]
min_confidence = 80

[tool.deptry]
known_first_party = ["myapp"]
""",
        ),
        "go": (
            ".golangci.yml",
            "yaml",
            "linters:\n  enable: [unused, dupl, gocyclo]\nlinters-settings:\n  gocyclo:\n    min-complexity: 15\n",
        ),
    },
    "hygiene.in_pr_ci": {
        "title": "Fail pull requests that add dead code or unused packages",
        "js": (WF, "yaml", "      - run: npx knip\n"),
        "python": (WF, "yaml", "      - run: vulture && deptry .\n"),
        "go": (WF, "yaml", "      - uses: golangci/golangci-lint-action@v6\n"),
    },
    "hygiene.in_local_gate": {
        "title": "Run the hygiene check before the agent finishes",
        "js": (".husky/pre-push", "bash", "npm run knip\n"),
        "python": (
            ".pre-commit-config.yaml",
            "yaml",
            """
repos:
  - repo: local
    hooks:
      - id: vulture
        name: vulture
        entry: vulture
        language: system
        pass_filenames: false
""",
        ),
        "any": (".claude/settings.json", "json", STOP_HOOK.replace("npm run check", "make hygiene")),
    },
    "hygiene.two_categories": {
        "title": "Also cap complexity and duplication",
        "js": (
            "eslint.config.mjs (add to the config array) and .jscpd.json",
            "js",
            """
{
  rules: {
    complexity: ["error", 15],
    "max-lines": ["error", { max: 500, skipBlankLines: true, skipComments: true }],
    "max-depth": ["error", 4],
  },
},
// .jscpd.json  (run: npx jscpd src)
// { "threshold": 3, "reporters": ["console"], "ignore": ["**/dist/**", "**/*.test.*"] }
""",
        ),
        "python": ("ruff.toml", "toml", '[lint]\nextend-select = ["C90"]\n\n[lint.mccabe]\nmax-complexity = 15\n'),
        "go": (".golangci.yml", "yaml", "linters:\n  enable: [dupl, gocognit]\n"),
    },
}
