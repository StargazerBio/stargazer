---
title: marimo-waits-for-mount
status: done
priority: high
created: 2026-12-04
pr: 209
---

A notebook relaunched after its previous edit pod died without a final save
comes up without marimo, and stays broken until it's relaunched again.

On 2026-12-05 crop-gmm's edit pod (`…-54dd64f765-9f4nx`, 4 GiB) was
OOM-killed at 01:47:56 UTC while shutting down, after Union deleted its app
at 01:47:09 (audit log: exit 137, `OOMKilled`). A killed pod gets no final
save, so the manifest kept it as `holder` (last written 01:40:23). The
relaunched pod (`…-6d768ddc4f-cz562`, started 01:56:25) waited out the
holder as designed ([[relaunch-save-race]]): `SG_HOLDER_WAIT_SECONDS`, 360 s.
But `runtime/launch-notebook.sh` gives the notebook file 120 s to appear
before it gives up on marimo, so marimo was never started. At 02:02:27 the
proxy took over, mounted the volume and served on 8080, with no marimo
behind it. The proxy's `[sg] waiting for …` line never reached the log
either: it `print`s to a pipe without flushing.

## Plan

On `fix/marimo-waits-for-mount`:

- [x] `runtime/launch-notebook.sh`: marimo waits for the notebook file for
      as long as the proxy is alive, not a fixed 2 minutes. A mount that
      fails already stops the proxy, so marimo never waits on nothing.
- [x] The proxy's output reaches the pod log as it's printed.
- [x] Docs: `docs/architecture/runtime.md` if it states the wait.
- [x] Verified in the built image with a mount that lands after 2 minutes,
      and with a proxy that dies before mounting.

## Verification recipe

Build the image from the branch and run `launch-notebook.sh edit <notebook>` with `SG_NOTEBOOK_MANIFEST` set and a stand-in `uvicorn` first on `PATH`: one that creates the notebook file after 150 s (expect marimo on 8081 after it appears, where `main`'s script prints `did not appear within 2 minutes`), and one that exits after 5 s without it (expect `the proxy exited before … appeared` and no marimo). A Python child printing an `[sg]` line through a pipe arrives at once. On the tenant, the case to watch: a relaunch after an edit pod died holding the notebook logs `[sg] waiting for …`, then `took over`, then `mounted`, and the editor loads.

Ran 2026-12-05 in the built image: all passed (stargazer PR 209).

## Outcome

Shipped in stargazer PR 209 (merge `650b4b08`): marimo waits for the notebook file as long as the proxy is alive, and the proxy's output is unbuffered. Verified in the built image per the recipe above (a mount landing at 150 s starts marimo where `main`'s script gave up; a proxy that dies ends the wait). Left: the tenant case (a relaunch after a pod died holding the notebook) is first exercised once a release carries it; the final save still skips the release when it raises.

Related: [[board]], [[relaunch-save-race]], [[unlimited-tier]]
