---
title: open-from-github-conflict
status: backlog
priority: normal
created: 2026-12-08
blocked_by:
  - workspace-assets-split
---

The dashboard's **Open from GitHub** fails silently when the workspace already holds a notebook with the same filename. Pasting `https://github.com/StargazerBio/community-notebooks/blob/4201d3de0c8e5ea0616d849c5f69db6f2d70dd17/scrna/clustering-pipeline.py` on the test account sent `POST /workspace/github`, which answered `409 {"error":"notebook already exists: scrna-seq-clustering.py"}` (measured 2026-12-08, browser network log). The page showed nothing and no card appeared, so it looks like the button does nothing. The filename comes from the notebook's `main_name`, so any newer version of a notebook already in the workspace can't be opened.

At least the dashboard should show the error. Better: offer to replace the existing copy or open the new one beside it under another name. A workspace notebook opened from GitHub also has no way to update to a newer commit (no Sync on its card), so whichever way this goes, decide how a workspace copy follows its source.

This is dashboard code, in the infra repo. It goes after `workspace-assets-split` (infra PR #89), which rewrites the same workspace routes and launch script.

Related: [[board]], [[scrublet-memory]]
