---
title: claude-token-format
status: done
priority: normal
created: 2026-11-29
pr: 65
---

The dashboard's Claude Code token field refuses a value that doesn't start like
a `claude setup-token` token (`sk-ant-oat01-`), saying what to paste instead,
and drops the line breaks a wrapped terminal puts in a copied token. The first
real use saved the sign-in page's one-time code (`<code>#<state>`), which
`claude setup-token` asks for along the way, and every notebook's Claude got a
401, with `/login` no way out since the env token wins. Infra branch
`fix/claude-token-format`, infra PR 65.

Verified on Union (`u-pryce`, dashboard `2026.11.27-c85b31c`): a made-up
`<code>#<state>` value saved from Settings showed the refusal, and the saved
token stayed "Set". Unit tests: 391 passed.

## Outcome

Shipped in infra PR 65 (merge `463a6c5`, 2026-11-29). The token field refuses
a value that doesn't start with `sk-ant-oat01-` and strips wrapped line breaks.
Verified on Union as above (refusal shown, saved token kept); 391 unit tests
passed. Nothing left; the merged PR had no comments.

Related: [[board]], [[claude-token-secret]]
