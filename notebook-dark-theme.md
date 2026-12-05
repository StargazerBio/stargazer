---
title: notebook-dark-theme
status: done
priority: normal
created: 2026-12-03
pr: 206
---

Hosted notebooks open in marimo's light theme beside a dark dashboard. They
should open dark, in the dashboard's palette (infra's
`app/templates/base.html`: the ink ramp, violet and green accents, IBM Plex),
using marimo's own config rather than the proxy's HTML injection. marimo is
bumped to its latest release first, so the styling targets the version it
ships on.

## Plan

On `feat/notebook-dark-theme`:

- [x] marimo 0.25.1 → 0.26.1: `pyproject.toml`'s pin, the image's
      `runtime/Dockerfile`, the locks (`cli/lock_envs.py`). Check what the
      runtime depends on still holds on 0.26: the `--sandbox=pixi` launch,
      `[server] follow_symlink`, `[experimental] external_agents`, the
      proxy's injection before `</body>`, and the stale-token 401 the proxy
      marks for reload ([[stale-notebook-session]]).
- [x] `runtime/marimo.toml`: `[display] theme = "dark"` and `custom_css`
      pointing at a stylesheet baked beside it, which maps the dashboard's
      palette and fonts onto marimo's dark theme.
- [x] Docs: `docs/architecture/runtime.md` where it describes the image's
      marimo config.
- [x] Verified in a locally built image, in edit and run mode, in the
      built-in browser.

## Verification recipe

Build `docker buildx build --platform linux/arm64 -f runtime/Dockerfile -t stargazer:notebook-dark-theme --load .` and serve a tutorial through the proxy in edit and run mode (contributing guide). Expect marimo's `<style title='marimo-custom'>` block and `"theme": "dark"` in each page, and in the browser a `#0c0d10` body, `--primary` `#b9a0ec` and IBM Plex Sans. A POST with a wrong `Marimo-Server-Token` still returns 401 with `x-stargazer-reload: true`. Stop the containers.

Ran 2026-12-03: all passed (stargazer PR 206). Locks: only marimo moved, task-image locks unchanged.

## Outcome

Shipped in stargazer PR 206 (merge `b6193767`): marimo 0.26.1, and hosted notebooks open in marimo's dark theme with `runtime/marimo.css` mapping the dashboard's palette and IBM Plex onto it, through marimo's own `custom_css`. Verified per the recipe above in a locally built arm64 image, edit and run mode, in the browser. Ships to hosted pods with release 2026.12.4. Left: the editor's syntax colours are marimo's own; the amd64 image wasn't built locally.

Related: [[board]], [[stale-notebook-session]], [[marimo-server-layer-symlinks]]
