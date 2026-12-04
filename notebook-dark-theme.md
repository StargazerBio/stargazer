---
title: notebook-dark-theme
status: doing
priority: normal
created: 2026-12-03
---

Hosted notebooks open in marimo's light theme beside a dark dashboard. They
should open dark, in the dashboard's palette (infra's
`app/templates/base.html`: the ink ramp, violet and green accents, IBM Plex),
using marimo's own config rather than the proxy's HTML injection. marimo is
bumped to its latest release first, so the styling targets the version it
ships on.

## Plan

On `feat/notebook-dark-theme`:

- [ ] marimo 0.25.1 → 0.26.1: `pyproject.toml`'s pin, the image's
      `runtime/Dockerfile`, the locks (`cli/lock_envs.py`). Check what the
      runtime depends on still holds on 0.26: the `--sandbox=pixi` launch,
      `[server] follow_symlink`, `[experimental] external_agents`, the
      proxy's injection before `</body>`, and the stale-token 401 the proxy
      marks for reload ([[stale-notebook-session]]).
- [ ] `runtime/marimo.toml`: `[display] theme = "dark"` and `custom_css`
      pointing at a stylesheet baked beside it, which maps the dashboard's
      palette and fonts onto marimo's dark theme.
- [ ] Docs: `docs/architecture/runtime.md` where it describes the image's
      marimo config.
- [ ] Verified in a locally built image, in edit and run mode, in the
      built-in browser.

Related: [[board]], [[stale-notebook-session]], [[marimo-server-layer-symlinks]]
