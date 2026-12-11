---
title: proxy-tidy
status: done
priority: normal
created: 2026-12-10
pr: 233
---
Header helpers out of the proxy into `notebook_header.py`, one `pixi-env.sh` for the prefix pipeline written three times, one header filter, HTML fragments as files, the SIGTERM chain explained once, `/__sg__/dashboard` removed. Found by the 2026-12-10 audit (group S-10).

## Outcome

Merged as #233 (d135fc8): the header helpers live in `runtime/notebook_header.py`, `runtime/pixi-env.sh` replaces the three copies of the prefix pipeline, the proxy has one header filter and its HTML fragments as files, and `/__sg__/dashboard` is gone. Verified by the unit tier (358 passed) and a locally built arm64 image: `pixi-env.sh` ran, `/__sg__/ready` went 503 then 200, `/__sg__/dashboard` returned 404, the agent context was seeded and the header's Python pinned. Left: the starting page and refused banner in a browser and the SIGTERM flush weren't exercised, and infra's `app/per_notebook.py` docstring still names `/__sg__/dashboard`.

Related: [[board]]
