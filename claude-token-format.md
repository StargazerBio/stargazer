---
title: claude-token-format
status: doing
priority: normal
created: 2026-11-29
---

The dashboard's Claude Code token field refuses a value that doesn't start like
a `claude setup-token` token (`sk-ant-oat01-`), saying what to paste instead,
and drops the line breaks a wrapped terminal puts in a copied token. The first
real use saved the sign-in page's one-time code (`<code>#<state>`), which
`claude setup-token` asks for along the way, and every notebook's Claude got a
401, with `/login` no way out since the env token wins. Infra branch
`fix/claude-token-format`.

Related: [[board]], [[claude-token-secret]]
