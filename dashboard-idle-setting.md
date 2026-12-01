---
title: dashboard-idle-setting
status: doing
priority: normal
created: 2026-11-29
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

- [ ] Setting `dashboard_idle_minutes` in `app/settings.py`: default 60 (today's
      value), a whole number of minutes from 5 to 480. 480 because the
      dashboard is small (100m CPU, 512Mi requested on the shared small node),
      so a working day costs little; under 5 a dropped network costs a cold
      start. Stored as its own state row like the others; a bad value is a
      400 and nothing is stored.
- [ ] Saving it applies it to the live app: the dashboard reads its own app
      (`App.get`, its name, `FLYTE_PROJECT`, the deploy domain), copies the
      pb2, sets `spec.autoscaling.scaledown_period` and calls `App.update`.
      Apply first, then store the row, so a failed apply stores nothing and
      returns the error. Same value as the live spec: no update.
- [ ] `deploy_dashboard` keeps the live app's `scaledown_period` when the app
      exists, else the 1 h default, so an `upgrade` never resets an owner's
      choice. The live spec is what carries it to the redeploy; the admin's
      machine never reads the user's state table.
- [ ] Settings modal: a "Dashboard" group with "Keep running after you leave"
      in minutes, help text in product terms (how long it stays up after
      your last visit; after that, opening it takes a moment to start).
- [ ] Unit tests in `tests/unit/test_dashboard.py` beside the idle-time ones:
      a saved value reaches `App.update`'s spec; an out-of-range value is a
      400 with nothing stored or updated; `deploy_dashboard` serves with the
      live app's period.
- [ ] `docs/architecture/app.md`: the Settings paragraph says the dashboard's
      own idle time is a setting, applied to the live app and kept across
      redeploys.
- [ ] Verify on Union as the test account: save 90 minutes from Settings; the
      app's spec reads a 90 min scaledown; redeploy the dashboard
      (`stargazer-users upgrade` for that project, or `deploy_dashboard`);
      the spec still reads 90 min and the modal still shows 90. Check that the
      dashboard pod is allowed to update its own app (it already serves
      notebook apps in the project, so expected yes) and what the update does
      to an open tab (a new revision is expected; the page should keep
      working). Deactivate the test dashboard afterwards.

Related: [[board]], [[dashboard-settings]], [[notebook-scaledown-setting]]
