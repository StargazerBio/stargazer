---
title: sdk-explorer
status: done
priority: normal
created: 2026-12-03
pr: 205
---

Build a small offline choose-your-own-adventure through the SDK import graph.
Start at `stargazer.server`, follow import lanes in either direction, scan
function/class planets, and reach a random system at least three jumps away.

## Verification recipe: SDK expedition

The generated page runs directly from disk with its graph renderer and source
atlas embedded, and records a completed mission against its shortest route.

### Sub-features

- Atlas: pydeps lanes plus AST docstrings and signatures, without SDK imports.
- Flight: initial dock, outbound/inbound jumps, visited chart, logbook.
- Scan: function or class signature and docstring.
- Mission: random reachable target at distance >= 3, final jump comparison.
- Offline: no network dependencies or console errors; reduced motion honored.

### How to get to it (user POV)

Run `cli/explorer/explore.sh` from the checkout and open `diagrams/explore.html`.

### Driving it

1. Generate the page with the diagrams pixi environment; expect exit 0 and an
   ignored HTML file. Check atlas edges against pydeps and AST fixture metadata.
2. Open its file URL in a browser with network access disabled. Confirm docked
   at `stargazer.server`, scan a planet, follow at least three lane buttons to
   the mission target, and read the completed mission and logbook.
3. Repeat with reduced motion and a narrow viewport; inspect the chart and
   collect page errors and console errors, expecting none.
4. Run the repo ruff gates and confirm generated output is untracked/ignored.

### Gotchas

The vendored renderer comes from the sibling infra checkout; an environment
variable can supply its path when checkouts have another layout.

## Verification evidence

`cli/explorer/explore.sh` exited 0 and generated an ignored, self-contained HTML file.
The embedded atlas has 65 modules, 314 directed import edges, and 208 planets;
source docstrings and every edge match AST/pydeps checks. The extraction fixture
passed without executing its source, including decorated async functions and
generic classes.

Headed Chromium opened the file URL with network disabled. Starting at
`stargazer.server`, scanned `_refusals`, then completed missions in 3 jumps
(shortest 3) and 5 jumps (shortest 3, with a two-jump detour). Both lane
directions, logbook, continued exploration, reduced motion and a 390px viewport
passed. No console/page errors or HTTP requests. Ruff, docstring coverage,
wiki lint, and unit-test commit hooks passed.

PR: https://github.com/StargazerBio/stargazer/pull/205

## Outcome

Shipped in stargazer PR 205 (merge `42c1e6a6`): `cli/explorer/explore.sh` generates an offline, self-contained page for exploring the SDK's import graph. Verified per the recipe above: atlas checked against pydeps and the AST, and missions completed in headed Chromium offline, at reduced motion and at 390px. Nothing left.

Related: [[board]]
