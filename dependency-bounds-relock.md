---
title: dependency-bounds-relock
status: backlog
priority: normal
created: 2026-12-10
---
Bound the open-ended ranges on packages whose API Stargazer imports (AGENTS.md's bounded-range rule), and install the image's runtime venv from the lock, as one deliberate relock with an image check. Found by the 2026-12-10 audit (groups S-8 and S-9); split out of `tooling-pins` because changing any PyPI spec makes pixi re-solve every PyPI package.

What the attempt measured: bounding `aiohttp`, `aiofiles`, `loguru`, `pyyaml`, `certifi`, `fastapi`, `uvicorn`, `websockets`, `zensical` and `mkdocstrings` and running `cli/lock_envs.py` moved about 33 packages in `pixi.lock`, `flyte` 2.15.0 → 2.15.1 among them, leaving the two env locks on 2.15.0 (`tests/unit/test_env_locks.py` fails until they're relocked with `--update`). It also resolved `google-re2` 1.1.20261208, which has no macOS wheel and fails to build from source.

## Plan
- [ ] Bound the ranges above to their current majors (0.x: current minor), and delete the unused `docs` extra (nothing installs `stargazer-bio[docs]`; the dev group has the same package).
- [ ] Relock all three locks together (`cli/lock_envs.py`, then `--update` on the env locks) so `flyte` matches everywhere; handle `google-re2` deliberately (a bound with its reason, or wait for a macOS wheel).
- [ ] The image's `runtime-env` stage installs the proxy's packages with `uv pip install --group ...:runtime` from `pyproject.toml` alone, outside `pixi.lock`, so the image can ship versions the unit tier never ran. Install it from the lock as the `sdk` stage does.
- [ ] Verify: unit tier, tasks tier, the image builds and a notebook pod starts (verify-stargazer).

Related: [[board]]
