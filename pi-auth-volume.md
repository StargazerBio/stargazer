---
title: Keep Claude and Pi state in notebook volumes
status: done
priority: normal
created: 2026-11-30
pr: 187
---

Persist the complete ~/.claude and ~/.pi directories in each notebook volume,
as the user requested. This replaces the earlier selective session/auth links.
Seed image-provided configuration without overwriting user settings. Use .claude and .pi directly in the notebook working directory. Keep marimo functionality unchanged.

PR: https://github.com/StargazerBio/stargazer/pull/187

## Plan

- Link ~/.claude and ~/.pi to .claude and .pi in the notebook folder after
  the notebook mounts. Copy missing image files before replacing home dirs.
- Update the guide and runtime architecture, including /login openai.
- Exercise whole-directory links and config seeding with fresh homes, then
  use Pi’s auth storage to check login/credential updates/logout and mode 0600.

## Verification recipe: whole agent directories

### Sub-features

- A1: the actual launcher links both agent directories into the notebook.
- A2: shipped Pi MCP configuration is seeded and user config survives relaunch.
- A3: stored login and updated credentials survive fresh homes and processes.
- A4: logout updates the persisted file; credentials remain mode 0600.

### How to get to it (user POV)

Open a workspace notebook’s terminal, run pi, then /login openai and choose
ChatGPT sign-in. Saved agent state is available after the notebook reopens.

### Driving it

Run this in the existing Linux image containing Pi 1.7, with the current
runtime folder mounted read-only at /updated and the scratch verification
folder at /probe. It needs a minimal notebook at
/probe/workspace/pi-probe/probe.py. Each phase has a fresh home and separate
Node process over the same simulated notebook volume; the real start_marimo
hook makes the links. The test uses synthetic OAuth fields and Pi’s actual
AuthStorage component; it makes no real sign-in or network refresh request.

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
    (home/'.pi/agent').mkdir(parents=True)
    shutil.copy('/home/flyte/.pi/agent/mcp.json',home/'.pi/agent/mcp.json')
    (home/'.claude').mkdir()
    (home/'.claude/settings.json').write_text('{"imageDefault": true}')
    env={**os.environ,'HOME':str(home),'SG_NOTEBOOK_MANIFEST':'synthetic-volume','PATH':str(bindir)+':'+os.environ['PATH']}
    script='MODE=edit; NOTEBOOK_PATH="$1/probe.py"; WORKDIR="$1"; WATCH=(); source <(sed -n "/^start_marimo() {/,/^}/p" /updated/launch-notebook.sh); start_marimo'
    subprocess.run(['bash','-c',script,'probe',str(volume)],env=env,check=True)
    auth=home/'.pi/agent/auth.json'
    assert (home/'.pi').is_symlink(),'Pi home directory is not linked into the volume'
    assert (home/'.claude').is_symlink(),'Claude home directory is not linked into the volume'
    assert (home/'.pi').resolve()==volume/'.pi'
    assert (home/'.claude').resolve()==volume/'.claude'
    assert (home/'.pi/agent/mcp.json').is_file(),'shipped MCP configuration was hidden'
    if stage=='login':
        (home/'.pi/agent/mcp.json').write_text('{"userSetting": true}')
        (home/'.claude/settings.json').write_text('{"userSetting": true}')
    else:
        assert (home/'.pi/agent/mcp.json').read_text()=='{"userSetting": true}'
        assert (home/'.claude/settings.json').read_text()=='{"userSetting": true}'
    subprocess.run(['node','--input-type=module','-e',js,stage],env=env,check=True,timeout=20)
    assert stat.S_IMODE((volume/'.pi/agent/auth.json').stat().st_mode)==0o600
    print('PASS:',stage,'through volume link with fresh home and Pi process',flush=True)
assert (volume/'.pi/agent/auth.json').read_text().strip()=='{}'
print('PASS: both agent directories persist; shipped config is seeded without replacing user changes; OAuth updates and logout persist with mode 0600')
```

### Gotchas

Pi’s MCP configuration is baked into its user directory, so linking a blank
volume directory directly over it would hide that configuration. cp -an seeds
missing image files while retaining user edits. The user chose the direct .claude and .pi layout in the notebook folder.

## Evidence

The probe failed first because ~/.pi was not a whole-directory link. With the
change, both links resolved inside the notebook folder, MCP configuration was
seeded and edited Pi/Claude settings survived subsequent fresh homes. Pi’s
AuthStorage passed synthetic login, credential rotation and logout from fresh
processes. Credential mode remained 0600. Independent review approved the
three-file change. Repository hooks passed including the unit suite and docs
compilation. The probe container removed itself. Real provider sign-in and
Union volume restart remain unverified; the probe used an existing image’s
installed Pi with the current launcher mounted read-only.

## Outcome

Merged in PR 187 with no comments or review follow-ups. The complete Claude
and Pi directories persist in the notebook volume. Synthetic credential
storage and relaunch checks passed; real provider sign-in and a Union restart
remain unverified. The merged worktree and local branch were removed.
The documentation and dashboard cleanup continues in [[agent-settings]].

Related: [[board]], [[pi-notebooks]], [[notebook-claude-sessions]], [[agent-settings]]
