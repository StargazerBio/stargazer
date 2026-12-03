---
title: dashboard-idle-setting
status: done
priority: normal
created: 2026-11-29
pr: 72
---

A dashboard scales to zero an hour after its last request, hardcoded in infra's
`app/dashboard.py` (`scaledown_after=timedelta(hours=1)`), and the next visit
waits on a cold start. Users find that short. Make it a setting in the
dashboard's Settings modal, beside the notebooks' "Keep running after you
leave", so each owner picks how long their dashboard stays up.

Fix is in `StargazerBio/infra`, branch `feat/dashboard-idle-setting`.

## Plan

The dashboard is deployed by an admin (`stargazer-users onboard`/`upgrade`,
through `app.deploy.deploy_dashboard`), not by itself, so a saved value has to
reach the live app and survive the next redeploy.

- [x] Setting `dashboard_idle_minutes` in `app/settings.py`: default 60 (today's
      value), a whole number of minutes from 5 to 60, per the requested scope
      revision on 2026-12-01. Under 5 a dropped network costs a cold start. Stored as its own state row like the others; a bad value is a
      400 and nothing is stored.
- [x] Saving it applies it to the live app: the dashboard reads its own app
      (`App.get`, its name, `FLYTE_PROJECT`, the deploy domain), copies the
      pb2, sets `spec.autoscaling.scaledown_period` and calls `App.update`.
      Apply first, then store the row, so a failed apply stores nothing and
      returns the error. Same value as the live spec: no update.
- [x] `deploy_dashboard` keeps the live app's `scaledown_period` when the app
      exists, else the 1 h default, so an `upgrade` never resets an owner's
      choice. The live spec is what carries it to the redeploy; the admin's
      machine never reads the user's state table.
- [x] Settings modal: a "Dashboard" group with "Keep running after you leave"
      in minutes, help text in product terms (how long it stays up after
      your last visit; after that, opening it takes a moment to start).
- [x] Unit tests in `tests/unit/test_dashboard.py` beside the idle-time ones:
      a saved value reaches `App.update`'s spec; an out-of-range value is a
      400 with nothing stored or updated; `deploy_dashboard` serves with the
      live app's period.
- [x] `docs/architecture/app.md`: the Settings paragraph says the dashboard's
      own idle time is a setting, applied to the live app and kept across
      redeploys.
- [x] Verify on Union as the test account: save 45 minutes from Settings; the
      app's spec reads a 45 min scaledown; redeploy the dashboard
      (`stargazer-users upgrade` for that project, or `deploy_dashboard`);
      the spec still reads 45 min and the modal still shows 45. Check that the
      dashboard pod is allowed to update its own app (it already serves
      notebook apps in the project, so expected yes) and what the update does
      to an open tab (a new revision is expected; the page should keep
      working). Keep the test dashboard available and let its idle timer scale it to zero,
      per the current verify-dashboard teardown guidance.

## Verification evidence

Infra PR: https://github.com/StargazerBio/infra/pull/72, commits `61b182a` and `396a4fd`.

- The control is capped at 60 minutes by user request (2026-12-01). All 492 Python tests passed with that scope; the final deploy test rerun passed all 26 tests. Ruff lint, formatting and diff checks pass.
- Devbox: modal rendered the dashboard field; a 45-minute save reached the live app (2700 seconds), and both the live period and saved modal value remained after redeploy. A 90-minute apply is rejected by the devbox's Knative admission webhook (window max 1 hour), and stores nothing. A pod-retention annotation probe was ignored by the devbox backend; redeploy removed that temporary probe.
- Union `u-pryce`: the admin API accepted 90 minutes, and a redeploy preserved 5400 seconds with the app active (revision 2811). The timeout was reset to 60 minutes afterwards so the next browser save of 90 exercises the pod's update permission. Live test runs: `[]`.
- Final-range devbox check: served input has max=60; submitting 61 with a save interval returns 400 without storing either; saving 60 applies 3600 seconds. Test timeout restored to 60. The 5–60 minute branch is redeployed to the Union test dashboard too.
- Union browser check passed as the owner: saved 45 minutes from Settings and saw the success message; live period became 2700 seconds (revision 2839). The open page remained usable and reloaded successfully. Redeploy preserved 2700 seconds with the app active (revision 2848); the browser loaded final version `2026.11.30-396a4fd` and Settings still showed 45. Notebook settings stayed at save interval 5 seconds and idle time 30 minutes. Teardown stopped no apps and live runs were `[]`; the dashboard stays available. PR is ready for review.

## Outcome

Shipped as StargazerBio/infra#72 (c51dc675): owners choose how long their dashboard stays warm in Settings, from 5 to 60 minutes (default 60); saving applies it to the live app, and redeploys keep the live period.

Verified with 492 Python tests, Ruff, and a devbox drive that saved 45 minutes and confirmed 2700 seconds before and after a redeploy; 61 is refused and 60 applies. On the Union test account `u-pryce` the owner saved 45 minutes from the Settings modal, the live period became 2700 seconds, and it survived a redeploy. Teardown left no live runs.

Nothing is left.

Related: [[board]], [[dashboard-settings]], [[notebook-scaledown-setting]]
