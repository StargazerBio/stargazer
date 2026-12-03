---
title: Hide external agent setup in notebooks
status: done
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


## Verification recipe: terminal tools and agent state audit

Audit on 2026-12-01 found two further gaps. Terminal Claude had no MCP
registration, since only the optional panel bridge injected it. Claude's
root ~/.claude.json also remained outside the persisted agent directories,
so its configuration reset when the container was replaced.

### Sub-features

- A1: Terminal Claude discovers the local Stargazer MCP registration and
  includes its tools in a model request.
- A2: Claude root configuration survives container replacement.
- A3: Claude and Pi conversations, saved settings and synthetic Pi login
  data survive replacement; missing image defaults are restored without
  nesting agent directories or overwriting saved settings.

### How to get to it (user POV)

Start Claude or Pi in the notebook terminal. Stargazer tools are available
without the Agents tab. Reopen a notebook after its pod stops and continue
the previous conversation with the saved configuration.

### Driving it

Use the existing instruction probe above as /tmp/sg-agent-context-probe.py.
For the MCP audit, set SG_AUDIT_MCP=1 and add an assertion after serializing
the Claude model requests that mcp__stargazer__list_tasks is present.
Save the following as /tmp/sg-runtime-audit.py. It starts the real image's
Stargazer MCP server with isolated stores and uses the actual Claude CLI.
The provider is synthetic and Docker networking stays disabled.

```python
import json,os,subprocess,time,urllib.request
from pathlib import Path
root=Path('/tmp/sg-audit');root.mkdir()
env={**os.environ,'STARGAZER_LOCAL':str(root/'local'),'STARGAZER_STORE_ROOT':str(root/'store'),'STARGAZER_INDEX_URL':str(root/'index.db'),'PINATA_JWT':''}
log=(root/'mcp.log').open('w+')
mcp_server=subprocess.Popen(['/opt/mcp/bin/stargazer','--http'],env=env,stdout=log,stderr=log)
try:
 for _ in range(100):
  if mcp_server.poll() is not None:
   log.seek(0);raise RuntimeError(log.read())
  try:
   urllib.request.urlopen('http://127.0.0.1:8000/mcp',timeout=.2)
  except urllib.error.HTTPError:break
  except OSError:time.sleep(.1)
 else:raise RuntimeError('MCP server did not start')
 result=subprocess.run(['claude','mcp','list'],capture_output=True,text=True,timeout=25)
 print(result.stdout,flush=True)
 assert result.returncode==0,(result.stdout,result.stderr)
 assert 'stargazer:' in result.stdout and 'Connected' in result.stdout,'Claude did not discover/connect its shipped MCP config'
 print('PASS: terminal Claude discovers and connects to the real local Stargazer MCP server',flush=True)
 # Repeat the mounted instructions / actual model-request verification while
 # the real local Stargazer MCP server is available.
 exec(compile(Path('/instructions-probe.py').read_text(),'/instructions-probe.py','exec'))
finally:
 mcp_server.terminate()
 try:mcp_server.wait(timeout=5)
 except subprocess.TimeoutExpired:mcp_server.kill();mcp_server.wait()
 log.close()

```

```sh
docker run --rm --network none --platform linux/arm64 --entrypoint bash \
  -e SG_AUDIT_MCP=1 \
  -v "$PWD/runtime:/updated:ro" \
  -v "$PWD/runtime/proxy.py:/usr/local/lib/sg_proxy.py:ro" \
  -v "$PWD/runtime/notebook_agent.md:/workspace/AGENTS.md:ro" \
  -v /tmp/sg-agent-context-probe.py:/instructions-probe.py:ro \
  -v /tmp/sg-runtime-audit.py:/audit.py:ro \
  stargazer:build-cache-probe -c \
  'cp /updated/claude.json "$HOME/.claude.json"; python /audit.py'
```

Save the state probe below as /tmp/sg-state-root-audit.py. Run it first with
argument first, then second, in separate disposable containers sharing a
scratch directory mounted at /uvol/mnt. Mount runtime at /updated, proxy.py
at /usr/local/lib/sg_proxy.py and notebook_agent.md at /workspace/AGENTS.md as
above. Each container first copies /updated/claude.json to ~/.claude.json,
matching a freshly created image's defaults; the launch hook must restore
the saved configuration. Both runs must exit 0. Against a4d1a8c's launcher
the second run fails because the saved Claude root preference is gone.

```python
import json,os,subprocess,sys,threading
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
phase=sys.argv[1]
volume=Path('/uvol/mnt'); notebook=Path('/workspace/state-probe');notebook.symlink_to(volume,target_is_directory=True)
file=notebook/'probe.py'
if phase=='first':
 file.write_text('import marimo\napp = marimo.App()\n')
 (volume/'.claude').mkdir();(volume/'.claude/settings.json').write_text('{"auditSavedPreference":"heron"}')
 (volume/'.pi/agent').mkdir(parents=True);(volume/'.pi/agent/settings.json').write_text('{"theme":"dark"}')
 (volume/'.pi/agent/auth.json').write_text('{"audit":"synthetic-not-a-credential"}')
root=Path('/tmp/sg-state-driver');root.mkdir();bindir=root/'bin';bindir.mkdir()
marimo=bindir/'marimo';marimo.write_text('#!/bin/bash\ntest -f AGENTS.md && test -f CLAUDE.md\n');marimo.chmod(0o755)
env={**os.environ,'SG_NOTEBOOK_MANIFEST':'probe','PATH':str(bindir)+':'+os.environ['PATH']}
shell='MODE=edit; NOTEBOOK_PATH="$1/probe.py"; WORKDIR="$1"; WATCH=(); source <(sed -n "/^start_marimo() {/,/^}/p" /updated/launch-notebook.sh); start_marimo'
subprocess.run(['bash','-eu','-c',shell,'probe',str(notebook)],env=env,check=True)
if phase=='second':
 assert json.loads((Path.home()/'.claude.json').read_text()).get('auditSavedRootPreference')=='heron','Claude root config lost across container replacement'
assert (Path.home()/'.claude').resolve()==volume/'.claude'
assert (Path.home()/'.pi').resolve()==volume/'.pi'
assert (volume/'.claude/settings.json').read_text()=='{"auditSavedPreference":"heron"}'
assert (volume/'.pi/agent/auth.json').read_text()=='{"audit":"synthetic-not-a-credential"}'
assert json.loads((volume/'.pi/agent/mcp.json').read_text())['mcpServers']['stargazer']['url']=='http://127.0.0.1:8000/mcp'
assert not (volume/'.pi/.pi').exists() and not (volume/'.claude/.claude').exists()
if phase=='first':
 config_path=Path.home()/'.claude.json'
 config=json.loads(config_path.read_text());config['auditSavedRootPreference']='heron';config_path.write_text(json.dumps(config))
print('PASS '+phase+': agent homes and saved settings preserved; missing Pi MCP default seeded without nesting',flush=True)
node='''import {SessionManager} from '/usr/local/lib/node_modules/@earendil-works/pi-coding-agent/dist/core/session-manager.js';
import fs from 'node:fs';
const meta='/uvol/mnt/pi-audit-id';
if(process.argv[1]==='first'){
 const s=SessionManager.create(process.cwd());
 s.appendMessage({role:'assistant',content:[{type:'text',text:'audit-heron'}],api:'openai-completions',provider:'audit',model:'audit',usage:{input:0,output:0,cacheRead:0,cacheWrite:0,totalTokens:0,cost:{input:0,output:0,cacheRead:0,cacheWrite:0,total:0}},stopReason:'stop',timestamp:Date.now()});
 fs.writeFileSync(meta,s.getSessionId());
}else{
 const s=SessionManager.continueRecent(process.cwd());
 if(s.getSessionId()!==fs.readFileSync(meta,'utf8'))throw new Error('Pi lost the previous session');
}
console.log('PASS: Pi real session manager '+process.argv[1]);'''
subprocess.run(['node','--input-type=module','-e',node,phase],cwd=notebook,check=True)
requests=[]
class Provider(BaseHTTPRequestHandler):
 def log_message(self,*a):pass
 def do_POST(self):
  data=json.loads(self.rfile.read(int(self.headers['Content-Length'])));requests.append(data)
  body=json.dumps({'id':'msg_state_probe','type':'message','role':'assistant','model':'claude-sonnet-4-6','content':[{'type':'text','text':'AUDIT_HERON'}],'stop_reason':'end_turn','stop_sequence':None,'usage':{'input_tokens':100,'output_tokens':5}}).encode()
  self.send_response(200);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
provider=ThreadingHTTPServer(('127.0.0.1',19099),Provider);threading.Thread(target=provider.serve_forever,daemon=True).start()
try:
 env={**os.environ,'ANTHROPIC_API_KEY':'synthetic-probe-key','ANTHROPIC_BASE_URL':'http://127.0.0.1:19099','CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC':'1','DISABLE_AUTOUPDATER':'1'}
 args=['claude','--print','--model','claude-sonnet-4-6','--tools','','--strict-mcp-config','--mcp-config','{"mcpServers":{}}','--output-format','json']
 if phase=='second':args.append('--continue')
 args.append('Remember AUDIT_HERON' if phase=='first' else 'What did we discuss?')
 r=subprocess.run(args,cwd=notebook,env=env,capture_output=True,text=True,timeout=45)
 assert r.returncode==0,(r.stdout,r.stderr)
 result=json.loads(r.stdout)
 if phase=='first':(volume/'claude-audit-id').write_text(result['session_id'])
 else:
  assert result['session_id']==(volume/'claude-audit-id').read_text(),'Claude lost the previous session'
  assert 'AUDIT_HERON' in json.dumps(requests),'Claude model request lost prior conversation'
 print('PASS '+phase+': real Claude session persists across container replacement',flush=True)
finally:provider.shutdown();provider.server_close()

```

### Evidence

Before the MCP fix, the real Claude CLI reported no configured MCP servers.
Afterward it connected to the real local Stargazer server and its model
request included mcp__stargazer__list_tasks. The real instruction-loading
checks for both agents continued to pass.

Before the root-config fix, the second container lost the saved preference,
even after its launch hook ran. After the fix both containers passed.
Pi's real SessionManager continued the same session; real Claude --continue
retained its session ID and sent the previous conversation to the synthetic
provider. Existing .claude/settings.json and .pi/agent/auth.json fixtures
were unchanged, and missing Pi MCP defaults were seeded without nesting.

Marimo's home config loaded successfully with follow_symlink retained; its
absolute home lookup is unaffected by the broker symlink. No additional
missing configuration was found in the reviewed startup paths.

### Gotchas

Do not bind-mount ~/.claude.json itself in the state probe: real startup
replaces it with a symlink into the notebook volume. Copy the source config
to the container's home before starting, as the image does. These are local
Linux startup tests with source overlays, not a live Union broker validation.
No running user notebook was changed or restarted.
Both follow-up commits passed repository checks: a4d1a8c registers terminal
Claude MCP, and 2015430 persists its root configuration.

## Outcome

Shipped as StargazerBio/stargazer#191 (851513d7): marimo's external Agents tab is hidden, the abbreviated AGENTS.md is seeded in the notebook folder with CLAUDE.md importing it, the Stargazer MCP server is registered for terminal Claude, and ~/.claude.json persists in the notebook volume.

Verified in Linux containers with the real Pi and Claude Code loaders and synthetic loopback providers: instruction loading through a broker-style symlink, the MCP connection, and session and preference persistence across container replacement each failed before the fix and pass after. Real marimo reported external_agents=false. All 36 proxy tests and the repository commit checks passed.

Left: no release image was built and no live Union broker mount was tested, and the Agents tab was not inspected visually. The changes reach users with the next released notebook image and a notebook restart.

Related: [[board]], [[pi-notebooks]]
