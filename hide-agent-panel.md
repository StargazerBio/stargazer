---
title: Hide external agent setup in notebooks
status: review
priority: normal
created: 2026-11-30
pr: 191
---

Hide marimo's external Agents tab using its supported experimental feature
flag. The stock setup instructions advertise separate ports that hosted
notebooks do not expose. Keep regular AI chat and terminal agents available.

## Verification recipe: external agent tab disabled

### Sub-features

- H1: The shipped runtime config disables external_agents.
- H2: A real marimo editor server loads that config and sends the disabled
  flag to the frontend, with terminal capability still available.

### How to get to it (user POV)

Open a notebook in edit mode. AI chat remains available without the external
Agents tab. Open the terminal for Claude Code, OpenCode or Pi.

### Driving it

Copy runtime/marimo.toml to .marimo.toml in a temporary directory. Launch
marimo 0.25.1 edit there with a minimal empty notebook, localhost binding,
--headless, --no-sandbox and --skip-update-check. Read the editor HTML and
verify its serialized user config has external_agents set to false.
Stop the temporary server afterward. Inspect marimo 0.25.1 app-chrome.tsx
for the feature flag's gating of the Agents tab and agent panel.

### Evidence

Measured: a real marimo 0.25.1 editor returned HTTP 200 and serialized
external_agents=false to its frontend from the shipped config. The existing
follow_symlink=true setting remained loaded. The temporary server stopped
after the check. Repository commit checks, including unit tests, docs build,
wiki lint and formatting, passed. Runtime PR: https://github.com/StargazerBio/stargazer/pull/191

### Gotchas

Computer-control permissions are unavailable in this session, so visual UI
verification cannot be claimed. No running user notebook is restarted and
no release or Union deployment is made for this default configuration edit.

Related: [[board]], [[pi-notebooks]]
