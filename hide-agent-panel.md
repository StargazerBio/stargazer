---
title: Hide external agent setup in notebooks
status: review
priority: normal
created: 2026-11-30
pr: 191
---

Hide marimo's external Agents tab using its supported experimental feature
flag. The stock setup instructions advertise separate ports that hosted
notebooks do not expose. Keep regular AI chat and terminal agents available.

Also restore abbreviated instructions inside hosted notebook folders. The
image still contains /workspace/AGENTS.md, but broker mount symlinks resolve
outside that parent. Seed AGENTS.md in the mounted folder before marimo starts
and add CLAUDE.md importing it; preserve existing files and symlinks.

## Verification recipe: external agent tab disabled

### Sub-features

- H1: The shipped runtime config disables external_agents.
- H2: A real marimo editor server loads that config and sends the disabled
  flag to the frontend, with terminal capability still available.

### How to get to it (user POV)

Open a notebook in edit mode. AI chat remains available without the external
Agents tab. Open the terminal for Claude Code, OpenCode or Pi.

### Driving it

Copy runtime/marimo.toml to .marimo.toml in a temporary directory. Launch
marimo 0.25.1 edit there with a minimal empty notebook, localhost binding,
--headless, --no-sandbox and --skip-update-check. Read the editor HTML and
verify its serialized user config has external_agents set to false.
Stop the temporary server afterward. Inspect marimo 0.25.1 app-chrome.tsx
for the feature flag's gating of the Agents tab and agent panel.

### Evidence

Measured: a real marimo 0.25.1 editor returned HTTP 200 and serialized
external_agents=false to its frontend from the shipped config. The existing
follow_symlink=true setting remained loaded. The temporary server stopped
after the check. Repository commit checks, including unit tests, docs build,
wiki lint and formatting, passed. Runtime PR: https://github.com/StargazerBio/stargazer/pull/191

### Gotchas

Computer-control permissions are unavailable in this session, so visual UI
verification cannot be claimed. No running user notebook is restarted and
no release or Union deployment is made for this default configuration edit.

## Verification recipe: mounted notebook instructions

### Sub-features

- C1: A notebook linked to a broker directory outside /workspace receives its
  instructions before marimo starts.
- C2: Pi discovers the abbreviated instructions from its actual cwd.
- C3: Claude imports the same instructions into its model request.
- C4: Existing user instruction files and symlinks are preserved.

### How to get to it (user POV)

Open a workspace notebook and start Claude or Pi in its terminal. The agent
receives Stargazer's abbreviated notebook instructions automatically.

### Driving it

The Linux runtime reproduction links /workspace/context-probe to a scratch
broker directory in /tmp. Before seeding, Pi's real resource loader sees no
instructions even though /workspace/AGENTS.md exists. Run the real launcher
function with a stub marimo executable, then verify Pi loads the full file
and Claude sends it to a synthetic loopback provider. Docker networking is
disabled; no real credentials or paid model calls are used.

Save the following script as /tmp/sg-agent-context-probe.py and run the command
below from the change's worktree. The cached Linux runtime has Pi 1.7.0 and
Claude Code 2.1.312; source mounts replace the launch hook, proxy and context
with this branch's files. This tests the Linux startup and actual agents, not
a new release image or a Union broker mount.

```python
import json,os,subprocess,tempfile
from pathlib import Path

root=Path(tempfile.mkdtemp(prefix='sg-context-'))
volume=root/'broker'/'channel';volume.mkdir(parents=True)
notebook=Path('/workspace/context-probe');notebook.symlink_to(volume,target_is_directory=True)
file=notebook/'probe.py';file.write_text('import marimo\napp = marimo.App()\n')
node='''import {loadProjectContextFiles} from '/usr/local/lib/node_modules/@earendil-works/pi-coding-agent/dist/core/resource-loader.js'; console.log(JSON.stringify(loadProjectContextFiles({cwd:process.cwd(),agentDir:'/tmp/pi-context-probe'})));'''
def pi_context():
 return json.loads(subprocess.check_output(['node','--input-type=module','-e',node],cwd=notebook,text=True))
before=pi_context();assert before==[],before
print('BEFORE: Pi 1.7.0 finds no instructions from broker-resolved cwd',flush=True)
bindir=root/'bin';bindir.mkdir()
marimo=bindir/'marimo';marimo.write_text('#!/bin/bash\ntest -f AGENTS.md && test -f CLAUDE.md && echo "PASS: real launch hook seeds instructions before marimo starts"\n');marimo.chmod(0o755)
env={**os.environ,'SG_NOTEBOOK_MANIFEST':'probe','PATH':str(bindir)+':'+os.environ['PATH']}
shell='MODE=edit; NOTEBOOK_PATH="$1/probe.py"; WORKDIR="$1"; WATCH=(); source <(sed -n "/^start_marimo() {/,/^}/p" /updated/launch-notebook.sh); start_marimo'
subprocess.run(['bash','-eu','-c',shell,'probe',str(notebook)],env=env,check=True)
context=pi_context();assert len(context)==1,context
assert context[0]['content']==Path('/workspace/AGENTS.md').read_text()
assert Path(context[0]['path']).parent==volume
assert (volume/'CLAUDE.md').read_text()=='@AGENTS.md\n'
print('AFTER: Pi 1.7.0 loads the full abbreviated instructions from the notebook volume',flush=True)
print('NOTEBOOK_CWD='+str(volume),flush=True)
# Keep the path for the Claude request probe in this container.
Path('/tmp/sg-context-cwd').write_text(str(volume))
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import threading
requests=[]
class Provider(BaseHTTPRequestHandler):
 def log_message(self,*args):pass
 def do_POST(self):
  data=json.loads(self.rfile.read(int(self.headers.get('Content-Length','0'))));requests.append((self.path,data))
  if 'count_tokens' in self.path:response={'input_tokens':100}
  else:response={'id':'msg_context_probe','type':'message','role':'assistant','model':'claude-sonnet-4-6','content':[{'type':'text','text':'CONTEXT_OK'}],'stop_reason':'end_turn','stop_sequence':None,'usage':{'input_tokens':100,'output_tokens':4}}
  body=json.dumps(response).encode();self.send_response(200);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
server=ThreadingHTTPServer(('127.0.0.1',19099),Provider)
threading.Thread(target=server.serve_forever,daemon=True).start()
try:
 env={**os.environ,'ANTHROPIC_API_KEY':'synthetic-probe-key','ANTHROPIC_BASE_URL':'http://127.0.0.1:19099','CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC':'1','DISABLE_AUTOUPDATER':'1'}
 result=subprocess.run(['claude','--print','--model','claude-sonnet-4-6','--tools','','--no-session-persistence','--output-format','json','Reply CONTEXT_OK'],cwd=notebook,env=env,capture_output=True,text=True,timeout=45)
 assert result.returncode==0,(result.stdout,result.stderr)
 messages=[data for path,data in requests if '/messages' in path and 'count_tokens' not in path]
 assert messages,'Claude did not send a model request'
 encoded=json.dumps(messages)
 assert "You're an agent working in a Stargazer notebook" in encoded,'Claude did not import abbreviated instructions'
 print('PASS: real Claude Code 2.1.312 includes the abbreviated instructions in its model request',flush=True)
 print('PASS: provider was a synthetic loopback server; Docker networking disabled',flush=True)
finally:server.shutdown();server.server_close()

```

```sh
docker run --rm --network none --platform linux/arm64 --entrypoint bash \
  -v "$PWD/runtime:/updated:ro" \
  -v "$PWD/runtime/proxy.py:/usr/local/lib/sg_proxy.py:ro" \
  -v "$PWD/runtime/notebook_agent.md:/workspace/AGENTS.md:ro" \
  -v /tmp/sg-agent-context-probe.py:/probe.py:ro \
  stargazer:build-cache-probe -c 'python /probe.py'
```

### Evidence

Measured: the pre-fix Linux reproduction found no ancestor instructions.
After the real launch hook ran, Pi loaded the full abbreviated file from the
resolved notebook volume; Claude's synthetic model request contained it too.
Three new regressions failed before implementation and passed afterward;
all 36 proxy tests passed. The final repository commit checks also passed,
including the full unit suite, docs build, wiki lint and formatting.
Implementation commit: 3153581 on PR 191. No running user notebook was restarted.

### Gotchas

Use bash -c for the container driver: a login shell resets the image PATH
and selects Python without the runtime dependencies. The live Union mount
and newly built release image have not been exercised by this reproduction.

Related: [[board]], [[pi-notebooks]]
