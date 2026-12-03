---
title: Report notebook SDK failures through the workspace publishing bot
status: doing
priority: normal
created: 2026-12-02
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
The App currently lacks Issues permission. Enable Issues write and approve
installation access before claiming a live GitHub submission is verified.

Related: [[board]]
