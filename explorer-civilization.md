---
title: Explorer civilization and the missing manifest
status: done
priority: normal
created: 2026-12-04
pr: 213
---

Give the offline SDK expedition a galactic civilization with social identity and conflict. Infrastructure supplies the habitats; SDK inhabitants include blessed Workflow rulers and sworn Tasks, helper squires, defined Asset underclasses and the even lower raw-keyvalue population. Notebook scientists create new inhabitants and potential rulers. The missing manifest connects these factions through testimony and a consequential choice.

## Verification recipe: Explorer civilization

The generated offline game presents faction transmissions, character testimony alongside actual source signatures, and two endings to the manifest expedition.

### Sub-features

- EC-1: Briefing and district transmissions establish the civilization.
- EC-2: Hailing actual SDK definitions shows their social identity and preserves source documentation.
- EC-3: Hyperlane navigation recovers the manifest and enables two distinct endings; exploration continues afterward.

### How to get to it (user POV)

Build with `cli/explorer/explore.sh`, then open `diagrams/explore.html`.

### Driving it

Build the real import atlas using pydeps and the local force-graph bundle. Serve the worktree locally with `python3 -m http.server 8765 --bind 127.0.0.1`; open `/diagrams/explore.html` in a browser. Expand the briefing, hail an inhabitant, follow real hyperlanes to the mission destination and choose an ending. Reload and choose the other ending. Check that navigation remains available and no ending can be chosen twice.

### Gotchas

The worktree can use the main checkout's already-installed diagrams Python environment to build without recreating it. Lore is fictional and separate from source docstrings. Raw keyvalues do not themselves define Python symbols: their voice is represented by the generic Asset class.

Related: [[board]]

## Verification evidence

Measured on the generated offline HTML in the in-app browser:

- EC-1: Briefing expanded successfully; Commons, Holdfasts, Fleet, Synod and notebook districts rendered the intended local transmissions.
- EC-2: Hailed an squire, generic Asset, Alignment, bwa_mem, preprocess_sample, and notebook my_workflow. Signatures and documentation remained visible alongside fiction. The Workflow's bespoke testimony appeared in the logbook; a repeat hail left the witness count at one. Notebook prototypes showed the experimental identity.
- EC-3: Broadcast ending reached after six jumps with four witnesses; sealed ending reached in three jumps (equal to shortest route) with one witness. Both hid the decision controls; navigation and subsequent notebook scans remained available. Browser console had no JavaScript errors.

Build: existing diagrams environment ran pydeps and `cli/explorer/explore.py` against the real source graph and force-graph bundle. Direct atlas checks confirmed seven roles and eight bespoke testimonies with real source matches. JavaScript syntax, Ruff and all pre-commit hooks passed; unit suite: 347 passed, 82 deselected. Local verification server stopped after the drive. No remote apps or runs started.

PR: https://github.com/StargazerBio/stargazer/pull/213. Code review approved with no findings.

## Outcome

Shipped in PR 213 (merged 2026-12-05): the offline import-graph explorer carries the Continuance civilization, faction transmissions, testimony beside real source signatures, and the Missing Manifest mission with two endings. Verified by building the real atlas and driving both endings in the in-app browser (evidence above). No review comments, nothing left.
