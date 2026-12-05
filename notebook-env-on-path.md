---
title: notebook-env-on-path
status: done
priority: normal
created: 2026-12-04
pr: 210
---

# The notebook terminal runs in the notebook's environment

An agent in a notebook's terminal couldn't import the notebook's packages. marimo's pixi sandbox only puts the kernel in the environment the PEP 723 header builds. The terminal is a child of the marimo server, which runs in the runtime venv (`/opt/venv`), so `python` there had none of the header's packages and none of its conda tools.

Notebooks are one per pod, so the pod has one environment to activate. The launch script installs it (`pixi install --script`) after the mount and exports its prefix as `SG_NOTEBOOK_ENV`. `~/.bashrc` activates it the way marimo activates the kernel's: `CONDA_PREFIX`, `CONDA_DEFAULT_ENV` and the prefix's `bin` first on PATH, with no activation scripts. pixi keeps a script's environment at one path per notebook (measured locally with pixi 0.84.1: re-installing after a header change updated the same prefix in place, and the new package imported right away), so marimo's own install finds the environment already built, and an agent's `pixi install --script` after editing the header updates the environment the terminal is already using. The agent panel is out of scope: it's disabled in `marimo.toml`.

- [x] Launch script installs the environment and exports `SG_NOTEBOOK_ENV`
- [x] `~/.bashrc` activates it
- [x] `notebook_agent.md` and `docs/architecture/runtime.md` say the shell is the notebook's environment
- [x] Verified in a locally built image, from marimo's terminal

## Verification recipe

Build `runtime/Dockerfile`, `docker run -p 8080:8080` it, open http://localhost:8080 and the terminal (ctrl+`). `echo $SG_NOTEBOOK_ENV; which python; python -c "import stargazer, sys; print(sys.prefix)"` should show the notebook's pixi prefix for both, and the kernel's `CONDA_PREFIX` in `/proc/<pid>/environ` should match. Evidence is in PR 210.

## Outcome

Shipped in PR 210. The launch script installs the notebook's environment and exports `SG_NOTEBOOK_ENV`; `~/.bashrc` activates it for marimo's terminal. Verified in a locally built image: the terminal's `python` is the notebook env's and imports `stargazer`, and the kernel's `CONDA_PREFIX` is the same prefix. A header edit updating the prefix in place was measured with pixi 0.84.1 locally, not in the image (pixi 0.83.0). Nothing left.

Related: [[board]] [[marimo-sandbox]]
