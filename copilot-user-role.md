---
title: copilot-user-role
status: later
priority: high
created: 2026-12-12
---

A container task can't reach its user's files on the tenant. Flyte adds copilot containers to the pod to download inputs and upload outputs, and they run as the namespace's service account. A user's role reaches their pods another way: the project's `environment_variables` setting puts `AWS_ROLE_ARN` on the task's container, and the copilot containers don't get it. So copilot calls S3 as `userflyterole`, which the user bucket refuses. This blocks every ticket in [[container-tasks]].

Measured 2026-12-12 in `u-pryce`: uploads fail with `AccessDenied … userflyterole … is not authorized to perform: s3:PutObject` on the user's raw data path. An input in the bucket isn't staged, and the tool then starts with an empty `/var/inputs`.

Sending the files through Union's own bucket isn't a way around it. The user's role can't write there (403, measured), and it would take users' private data out of the bucket that isolates them.

## Without Union: signed links in, a write-only grant out

Giving the shared role the whole user bucket would unblock container tasks and undo [[per-user-storage-isolation]]: its trust policy admits every service account in the cluster, so any user's code could then reach every user's files. Two narrower pieces do the same job, both ours:

- **Inputs: no grant.** The parent task runs as the user. It signs a link to each input, and passes a `File` with that link and the content's hash. Measured 2026-12-12: a container task in another project, running as the shared role, read a 27-byte and a 2 GiB file from `u-pryce`'s prefix this way (12 s and 68 s for the whole run). A link with a bad signature fails the run with copilot's download error, where an unreadable `s3://` input starts the tool with nothing.
- **Outputs: `s3:PutObject` only, on `users/*/flyte/raw/*`.** The shared role can't read, list or delete there. In infra's `aws/storage.tf`: an allow statement for the role, and its deny narrowed to everything else. Untested: whether copilot's upload needs more than `PutObject`, which takes an apply to find out.

Limits: a link lasts as long as the role session that signed it, at most 1 hour now (`MaxSessionDuration` 3600, up to 12 hours), so a container that waits longer for a node fails its download. The parent signs with a fresh session, not one near its end. Write-only still lets one user's code overwrite another's output if it knows the path, so an output is checked or copied out of `flyte/raw` before it's trusted as an asset. Option 1 below has neither limit, and is still the better end state.

Not tried: the init container [[container-tool-runner]] adds to each pod could also fetch the inputs, with `AWS_ROLE_ARN` set on it to the user's role, which would do away with the signed links. Uploading the same way needs a sidecar that outlives the tool, so more of copilot's job becomes ours.

## Options from Union

1. **The `default` service account of each `u-*` namespace carries the user's role (recommended).** Every container in the pod then gets it, copilot included. The role's trust policy already names `system:serviceaccount:<project>-<domain>:default`, and its policy already covers the project's run metadata in Union's bucket, where copilot reads inputs and writes outputs. The annotation is Union's: its Terraform and cluster resource templates own it and would undo a change of ours. So this is a request to Union, for a template that fills in the role per project.
2. **A service account of our own per project**, chosen with the `security.service_account` setting. Our code can set the setting and the role's trust policy, but somebody has to create the account in the cluster, and we don't write to the tenant's cluster.
3. **A Kubernetes `PodTemplate` with a `default-init` container** carrying the variables. Flyte merges it into every init container after adding copilot (read in upstream's `pod_helper.go`; not tested on Union). It needs the same cluster write as option 2, and it's easier to break.
4. **Union passes a project's environment variables to copilot.** The cleanest for everyone, on Union's schedule. Worth asking for in the same message as option 1.

5. **A patched copilot.** Ruled out 2026-12-12: we won't ask Union to patch it. It already reads every output to upload it, so it could work out the CID in the same pass and return it as the file's hash, a field the uploader leaves empty today (read in upstream's `flytecopilot/data/upload.go`, which is open source and in Go, like the CID program's prototype). Run as the user's role, it would also do away with the signed links, the write-only grant and the init container. But one image serves the whole cluster, `public.ecr.aws/unionai/flytecopilot`, set in Union's own operator config, so Union has to run the patch or take it upstream.

## Plan

- [ ] infra: the write-only grant in `aws/storage.tf`, applied by the user, then the recipe below with a signed input
- [ ] infra: onboarding raises the user roles' `MaxSessionDuration`
- [ ] The user asks Union for option 1, and option 4 as the longer fix
- [ ] Onboarding and re-onboarding (infra, `stargazer_users/`) apply or check whatever option lands
- [ ] If the service account carries the role, decide whether the `AWS_ROLE_ARN` project variables go
- [ ] Run the recipe below in both test accounts' projects

## Verification recipe

COPILOT-ROLE: a container task reads an input from the user's bucket and writes its output there.

1. As a user's own task, store a small file as an asset.
2. From a checkout, with `~/.flyte/union.yaml` and the user's project, run a `ContainerTask` on `quay.io/biocontainers/samtools:1.24--h9dcdb79_1` with that file as its input and `sh -c "wc -c /var/inputs/<name> > /var/outputs/n.txt"`.
3. Passes: the run succeeds, the count is the file's size, and the output's URI is under the user's raw data path. Fails as today: `OutputUploadFailed` or an `AccessDenied` naming `userflyterole`.
4. The same task given another user's file must fail.

Related: [[board]], [[container-tasks]], [[per-user-storage-isolation]], [[flyte-io]]
