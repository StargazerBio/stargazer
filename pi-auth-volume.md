---
title: Keep Pi login in the notebook volume
status: review
priority: normal
created: 2026-11-30
pr: 187
---

Keep Pi’s auth.json in each notebook’s volume, as requested by the user, so
subscription sign-in and refreshed OAuth credentials survive pod replacement.
Use one startup link beside the existing session link; no credential sync,
checkpoint or app-level login flow. Document /login openai in the terminal.

## Plan

- Link ~/.pi/agent/auth.json to .pi-auth.json after the notebook mounts.
- Update the agent guide and runtime architecture to describe persistent login.
- Verify Pi’s own auth storage writes, reopens, updates and removes credentials
  through the link from fresh homes and processes, preserving mode 0600.

## Verification recipe: Pi auth persistence

### Sub-features

- A1: the actual launcher links the auth file into the notebook folder.
- A2: stored login and refresh state survive a fresh home and Pi process.
- A3: logout updates the persisted file; credentials remain mode 0600.

### How to get to it (user POV)

Open a workspace notebook’s terminal, run pi, then /login openai and choose
ChatGPT sign-in. Reopen the notebook after its pod stops; Pi loads the login.

### Driving it

Run the probe below in the existing Linux image containing Pi 1.7, with the
current runtime directory mounted read-only at /updated and the scratch
verification directory at /probe. It uses Pi’s actual AuthStorage component
and synthetic OAuth fields. Each phase has a fresh home and separate Node
process over the same simulated notebook volume; the real start_marimo hook
makes the links. No real provider sign-in or network refresh is performed.

```python
"""Exercise the real launch hook and Pi auth store across fresh homes/processes."""
import os, shutil, stat, subprocess, tempfile
from pathlib import Path
root=Path(tempfile.mkdtemp(prefix='pi-auth-volume-'))
volume=root/'notebook';volume.mkdir()
shutil.copy('/probe/workspace/pi-probe/probe.py',volume/'probe.py')
bindir=root/'bin';bindir.mkdir()
marimo=bindir/'marimo';marimo.write_text('#!/bin/bash\nexit 0\n');marimo.chmod(0o755)
js=r'''
import assert from 'node:assert/strict';
import {AuthStorage} from '/usr/local/lib/node_modules/@earendil-works/pi-coding-agent/dist/core/auth-storage.js';
const store=AuthStorage.create();
const stage=process.argv[1];
if(stage==='login'){
 await store.modify('openai',()=>({type:'oauth',access:'synthetic-access-1',refresh:'synthetic-refresh-1',expires:Date.now()+3600000}));
}else if(stage==='refresh'){
 const saved=await store.read('openai');
 assert.equal(saved.access,'synthetic-access-1');assert.equal(saved.refresh,'synthetic-refresh-1');
 await store.modify('openai',v=>({...v,access:'synthetic-access-2',refresh:'synthetic-refresh-2'}));
}else{
 const saved=await store.read('openai');
 assert.equal(saved.access,'synthetic-access-2');assert.equal(saved.refresh,'synthetic-refresh-2');
 await store.delete('openai');assert.equal(await store.read('openai'),undefined);
}
'''
for stage in ('login','refresh','logout'):
    home=root/stage;home.mkdir()
    env={**os.environ,'HOME':str(home),'SG_NOTEBOOK_MANIFEST':'synthetic-volume','PATH':str(bindir)+':'+os.environ['PATH']}
    script='MODE=edit; NOTEBOOK_PATH="$1/probe.py"; WORKDIR="$1"; WATCH=(); source <(sed -n "/^start_marimo() {/,/^}/p" /updated/launch-notebook.sh); start_marimo'
    subprocess.run(['bash','-c',script,'probe',str(volume)],env=env,check=True)
    auth=home/'.pi/agent/auth.json'
    assert auth.is_symlink(),'Pi auth.json is not linked into the volume'
    assert auth.resolve()==volume/'.pi-auth.json'
    subprocess.run(['node','--input-type=module','-e',js,stage],env=env,check=True,timeout=20)
    assert stat.S_IMODE((volume/'.pi-auth.json').stat().st_mode)==0o600
    print('PASS:',stage,'through volume link with fresh home and Pi process',flush=True)
assert (volume/'.pi-auth.json').read_text().strip()=='{}'
print('PASS: login state and refreshed credentials survive; logout updates the same file; permissions 0600')
```

### Gotchas

The link starts dangling until Pi first writes credentials. Its file backend
creates the target with mode 0600 and locks the resolved path; test both the
first creation and later writes through the link.

## Verification evidence

PR: https://github.com/StargazerBio/stargazer/pull/187

The probe failed first because auth.json had no volume link. With the one-line
startup link added, Pi 1.7’s AuthStorage passed all three phases: synthetic
login creation, reloading and modifying access/refresh credentials from a
fresh home and process, and logout from another fresh home/process. The file
remained mode 0600 and logout left an empty auth object in the volume.
Repository hooks passed, including formatting, docs compilation and the unit
suite. Independent review approved the three-file change. The probe container
removed itself. Real sign-in, network OAuth refresh and a Union volume restart
were not exercised; this used the existing image’s Pi with the updated launch
script mounted read-only.

Related: [[board]], [[pi-notebooks]], [[notebook-claude-sessions]]
