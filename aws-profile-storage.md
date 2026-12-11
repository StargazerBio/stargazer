---
title: aws-profile-storage
status: done
priority: normal
created: 2026-12-10
pr: 226
---

Locally, a bucket store didn't sign with a named `AWS_PROFILE`. Flyte's S3 storage only builds a profile credential provider when `AWS_CONFIG_FILE` is set too. Without it, obstore tries the EC2 metadata endpoint and times out, so rendering a notebook against the Union store needed the profile's credentials exported as env vars. `stargazer.config` now defaults `AWS_CONFIG_FILE` to `~/.aws/config` when a profile is named.

## Verification recipe

From a checkout, with `AWS_PROFILE=<profile>`, no `AWS_ACCESS_KEY_ID`/`AWS_CONFIG_FILE`, and `AWS_REGION=us-west-2`:
```python
import asyncio, stargazer, flyte.storage as s
print(asyncio.run(s.exists("s3://<a readable object>")))
```
Expect `True` within a few seconds. On the old code it fails after about 20 s with a PUT to `169.254.169.254`.

## Outcome

Merged as #226: `stargazer.config` defaults `AWS_CONFIG_FILE` to `~/.aws/config` when `AWS_PROFILE` is set. Verified by the recipe above: a profile-only read failed after 19 s on `main` and succeeded in 2.3 s on the branch. Left: none.

Related: [[board]]
