---
title: Report notebook SDK failures through the workspace publishing bot
status: done
priority: normal
created: 2026-12-02
pr: 197
---

Add prepare_issue_report and submit_issue_report to the shipped notebook MCP.
The dashboard submits public reports to StargazerBio/stargazer as its existing
stargazer-workspaces App. Its GitHub key stays in the dashboard. Accept the
signed identity of the dashboard's own project API key on the reporting route
only, alongside owner/admin access. No new user GitHub login.

A report contains caller-reviewed public text and clearly labeled MCP versions;
no files or data are uploaded. A durable report-ID claim prevents duplicates
after lost responses. The App needs SDK repo access and Issues write permission.

## Verification recipe: notebook issue reporting

### Sub-features
- Preparation makes a local draft and labels server/kernel environments.
- A signed project key can report only to its own dashboard, gaining no page access.
- The publishing App submits SDK reports without breaking notebook publication.
- Completed retries return the stored result; uncertain requests never repost.

### How to get to it (user POV)
Ask a notebook agent to prepare and submit an SDK failure with its MCP tools.

### Driving it
Run the SDK and dashboard unit tiers, including signed-token authorization,
request validation and GitHub transport checks. Exercise both tools through
MCP and the real dashboard endpoint over HTTP. Drive the hosted test account
if App permissions and the Union session permit it; report any blocked surface.

### Gotchas
Union auth discovery returns `flyte-authorization` for RPCs, but the public
app gateway expects `Authorization`. The same signed project token reaches
request validation (422 for deliberately invalid text) when sent with the latter.
The project token's signed subject equals its API client ID. Both facts were
measured on the hosted test dashboard.

Issues write is now enabled on the App. Live issue submission still cannot
obtain an installation token for the SDK repository (dashboard 503). Check the
App installation's selected repositories and stored private key. No issue was
created, so bot authorship is not yet verified.

## Review and verification evidence

SDK PR: https://github.com/StargazerBio/stargazer/pull/197
Dashboard PR: https://github.com/StargazerBio/infra/pull/77

- SDK unit tier: 335 passed; all commit hooks passed.
- Dashboard unit tier: 503 passed; Ruff passed.
- Independent reviewer approved both changes and final header normalization.
- Actual MCP client through a local HTTPS dashboard, token exchange and JWT
  signature verification, then GitHub HTTP transport: passed, including retry.
  Only external Union/GitHub services were substituted for this local drive.
- Hosted auth probe: `uk9dkvvg4rxz44tv7pz5`, succeeded; Authorization variant
  received 422 from the real report validator. Discovered RPC-header variant
  received 302, now covered by the SDK regression test.
- Hosted submission probe: `ur2cc65hxbnvllkdslp8`, refused because an App token
  for the SDK repository was unavailable. Both PRs remain drafts for this reason.
- All runs started for this check are terminal. Live-run lists are empty in
  u-pryce and flytesnacks. Existing real notebook apps were left untouched; the
  test dashboard remains available under its normal idle policy.

Repeat the local checks from the two branch worktrees:

```bash
pixi run pytest tests/unit/test_issue_reporting.py
uv run pytest tests/unit/test_issues.py tests/unit/test_community_notebooks.py
```

For the hosted check, run a Flyte task in u-pryce with its UNION_API_KEY secret
as `_UNION_EAGER_API_KEY` and the SDK branch in its bundle. Call
`stargazer.issue_reporting.prepare` and `submit` against the test dashboard,
then submit the same report ID/text again and check that only one bot-authored
issue exists. Use synthetic public text and close that verification issue.
The task image must be a normal Flyte image with the SDK and MCP extra; the
notebook image's Docker entrypoint starts a notebook server when used as a task.


## Outcome

Shipped as StargazerBio/stargazer#197 (d6ead7b0) and StargazerBio/infra#77 (8b6fafd): the notebook MCP gains prepare_issue_report and submit_issue_report, and the dashboard accepts reports on POST /issues, creating them as the stargazer-workspaces App.

Verified with the SDK unit tier (335 passed) and the dashboard unit tier (503 passed), an independent review with no actionable findings, and a local drive of the real MCP client through an HTTPS dashboard to the GitHub transport (token exchange, JWT signature checks, issue creation and duplicate retry), with Union and GitHub substituted. On the hosted test account the signed project token reached request validation (HTTP 422).

Left: live bot submission was not verified before merge. The App could not obtain an installation token for the SDK repository (dashboard HTTP 503), so no bot-authored issue has been created. Check the installation's selected repositories and the dashboard's stored App credential, then run the hosted submit-and-retry check from the recipe above. Deploy the dashboard endpoint before rolling out the SDK.

Related: [[board]]
