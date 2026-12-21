---
name: audit
description: Sweep Stargazer and its infra repo for inelegance and inconsistency, and prove each finding before reporting it. Covers dead or condensable modules, defensive code, repeated code that wants a helper, the same thing done two ways, unnecessary or excessive tests, and docs that overexplain or are out of date. Use when asked to audit, sweep, tidy or find cruft across the codebase or a named part of it.
---

# Audit

Find what makes the code larger, harder to read or less consistent than it needs to be, and prove each finding before it reaches the report. Bugs go to `bug-fix`, and a diff goes to `code-reviewer`. This skill is for the codebase as it stands.

**A finding is a claim with a cost.** Each one names its sites, shows the proof and states what changes. Something that only reads as untidy to you has no concrete cost (extra lines, an extra concept, two places that drift, a reader sent the wrong way), so it isn't a finding. Ten proven findings are worth more than fifty plausible ones, because every false finding costs the user a review cycle.

## Scope

By default the audit covers everything, at `origin/main` of both repos. The user can name a narrower part instead. Audit `origin/main` from a clean checkout, not a feature branch with work in flight. The infra repo is the sibling checkout, `$MAIN/../infra`, with `MAIN=$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)")`.

| Area | Where |
|---|---|
| SDK | `src/stargazer/`: assets, tasks, workflows, utils, notebooks and the top-level modules |
| Pod runtime | `runtime/` |
| Tooling | `cli/`, `devbox/`, `.github/workflows/`, `.pre-commit-config.yaml`, `pyproject.toml` and the env headers |
| Tests | `tests/`, every tier |
| Docs | `docs/`, `zensical.toml`'s nav, module docstrings and comments |
| Harness | `AGENTS.md`, `.claude/skills/`, `.claude/agents/`, the wiki in `.claude/context/` |
| Infra | every top-level package in `$MAIN/../infra`, its `aws/`, tests, docs and its own `AGENTS.md` and skills |

## What to look for

**Dead code.** Modules, functions, classes, parameters, config keys, env vars and dependencies that nothing uses. Grep misses a lot of callers here, so check each of these before calling anything dead:
- `registry.py` discovers tasks and the MCP server serves them, with no import at the call site.
- Notebooks import SDK functions by name, and `@app.function` exports are imported across notebooks.
- The infra repo imports Stargazer modules at its pinned commit, so those imports are API.
- `$MAIN/../community-notebooks` imports the SDK too.
- Pre-commit hooks, the `Dockerfile`, GitHub workflows and shell scripts reach code by path or string.
- YAML bundles and `_asset_key` values reach assets by string.
- A package re-export in `__init__.py` is public, but backwards compatibility isn't a reason to keep it (AGENTS.md). Report it with the external callers you found, or with none.

**Condensable.** A module that holds one helper for one caller. Two modules that cover the same concern. A wrapper that only forwards its arguments. A parameter that every caller passes the same value. A config knob that nothing sets. A class that could be a function.

**Defensive code.** A check, retry, fallback or wrapper for a case that never happened, or that repeats what Flyte, the storage client or a type already guarantees. Show that nothing reaches it, or that the layer below already raises. Propose deleting it, with a sentence in the docstring or guide if the limit matters to an author.

**Repetition.** The same block in three or more places, since two is often clearer than a helper. For each, propose the helper: its name, its signature, the call sites it replaces, and its home. The home is the lowest import layer every caller can import, per `src/stargazer/ruff.toml`. Drop the proposal if the helper needs flags to cover callers that really differ, because that is worse than the copies. The two repos share code only through the pin, so a copy across them is not a finding. Tests may repeat setup when it keeps each test readable on its own, so prefer a fixture only where the copies already drift or run long.

**Inconsistency.** The same thing done two ways, whether naming, error handling, logging, path handling, env var reads outside `config.py`, how a task raises on a missing input, resource declarations, docstring shape, version pin style or comment style. AGENTS.md states most of these conventions, so check it first. Name the way to keep (the documented one, or else the majority) and list the sites that differ.

**Tests.** Measure them against the rules in AGENTS.md and the `write-tests` skill:
- a test that restates configuration
- a test that would still pass if the code under test returned `None`
- a test of Flyte, marimo or a library rather than of Stargazer
- two tests that cover the same branch
- mocking so heavy that the test checks the mock
- a test of behavior that no longer exists
- near-duplicates that could be one `parametrize`
- an unused fixture
- a test in the wrong tier

To show that two tests overlap, show it from coverage (`COVERAGE_CORE=ctrace pytest --cov --cov-context=test`), not from their names. Coverage's default core on Python 3.14 records contexts for only some of the tests, which is why `ctrace` is set.

**Docs.** Out of date means the doc names a file, symbol, flag, env var or command that is gone or behaves differently. Check the name in the code, and run the command when that's cheap. Overexplained means an architecture doc that carries per-function mechanics or code, an example copied across docs, a guide explaining basics to a competent reader, hedges and restated context, or history and decision logs in a durable doc. The `write-docs` skill is the bar. Also check for:
- a doc missing from the nav
- a user-facing surface that leaks internals (vendor names, env vars, ticket references)
- a docstring that no longer matches its signature
- a `spec:` line that points at the wrong doc
- a comment that restates the next line

The README is the humans' own, so report its drift and never edit it.

**Harness.** A skill or agent that holds per-feature specifics, a stale path or rule in a skill, and AGENTS.md rules that contradict each other or the code.

**Out of scope:** bugs, performance, and anything the rules allow on purpose, such as a ruff exception with its reason or a devbox quirk in `devbox/setup.sh`. An open security hole goes only to the gitignored `$MAIN/.claude/security/`, never into the report.

## Method

1. **Run the mechanical checks first.** `pixi run python cli/wiki_lint.py`, the nav check from AGENTS.md, and the unit tier with coverage (`pixi run pytest --cov=stargazer --cov-report=term-missing`). If you use a dead-code finder such as `pixi exec vulture src`, treat what it reports as candidates, never as findings.
2. **Fan out by area.** Brief one read-only subagent per area, all in parallel, on a lower model. Give each its area, the categories above, the evidence bar and the finding format below. Tell each one that a finding it can't prove is a question to list separately, not a finding.
3. **Verify every finding yourself.** A subagent's report is a claim. For dead code, rerun the search across both repos, community-notebooks and string references. For repetition, open each site. For a stale doc, find the line in the code it contradicts. Drop whatever doesn't hold up, and drop taste that has no concrete cost.
4. **Group and rank.** Group findings into changes, where each group is one coherent PR (AGENTS.md allows one change per worktree) or a ticket when it needs design first. Small doc fixes ride along with a related group. Rank the groups by payoff (lines and concepts removed, drift prevented) over effort and risk. Run `blast-radius` on any group that touches stored keyvalues, the MCP wire format, images or the infra pin.

## Finding format

- **What:** one sentence.
- **Where:** a `file:line` for every site.
- **Proof:** the search that returns nothing, the sites side by side, or the doc line against the code line, labeled measured, inferred or guess.
- **Remedy:** concrete, such as "delete X", "extract `name(args)` into `utils/y.py` and replace sites A, B and C", or "say Z instead".
- **Payoff:** what it removes or prevents.

## Report

Write the full report to `scratch/audit-<YYYY-MM-DD>.md` (gitignored), with the groups in ranked order, each group's findings, and then the questions and the candidates you dropped, each with why. In the reply, summarize the top groups and link the file. Then ask which groups to act on. Each accepted group gets its own worktree, branch and PR, or a ticket when it needs design, per AGENTS.md.
