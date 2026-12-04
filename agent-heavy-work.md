---
title: agent-heavy-work
status: review
priority: normal
created: 2026-12-03
pr: 202
---

On 2026-12-03 the terminal agent in `crop-gmm`, asked to run the workflow end
to end on a small subset, cut the subset inside the notebook pod: it
downloaded the W03 reference and three samples' FASTQs, then ran `bwa index`
and `bwa mem -t 8` there. The pod's 4 GiB limit OOM-killed the container,
taking the agent and its downloads with it.

The notebook agent's instructions (`runtime/notebook_agent.md`) now say the
pod is sized by `main_env`, where to read its memory limit, that heavy work
(including cutting subsets of large inputs) runs on the cluster as a task,
and that work which must run in the notebook waits for the user to raise
`main_env` and relaunch.

Related: [[board]], [[relaunch-save-race]]
