---
title: "Infra: repeated error handling, leftovers and stale docs"
status: backlog
priority: low
created: 2026-12-22
---

What the simplicity audit of 2026-12-22 found in infra and left for later. These are the auditor's claims, so check each before changing it. About 200 lines.

- [ ] Every settings, launch and workspace route wraps itself in the same try/except (`app/route_helpers.py`'s `_failed`). One `Exception` handler in `app/errors.py` could answer the same 500; tests then need `raise_server_exceptions=False`.
- [ ] Two parsers for the notebook header: `app/community_notebooks.py` and `app/notebook_meta.py`.
- [ ] `app/community_listing.py` checks the catalog's paths and commits again after community-notebooks' CI did.
- [ ] Leftovers: the `section` parameter in `app/workspace.py`, the seed checks in `app/notebooks.py`, missing-visitor handling after `CurrentUser` has already answered 401, the same tuple under two names in `app/launch.py` and `app/notebook_budget.py`.
- [ ] Stale text: `app/per_notebook.py` on `/__sg__/dashboard`, `app/config.py` and `app_internals.md` on `app/proxy.py`, and `app_internals.md` on `_shell_env`, `_serve_notebook`, `_parse_nb_name` and `workspace_on`.
- [ ] `docs/architecture/app.md` and `app_internals.md` describe the dashboard twice. Keep what the code can't say.

In the SDK, from the same audit: `cli/upload_to_pinata.py --update-config` edits a test file, and `package.yml` and `release.yml` build and check the wheel in two ways.

Related: [[board]]
