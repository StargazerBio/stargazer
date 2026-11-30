---
title: Pi in notebook terminals
status: done
priority: normal
created: 2026-11-29
pr: 186
---

Pi runs in the notebook terminal. The user explicitly clarified that marimo’s
functionality must remain unchanged. Pi’s session files use the notebook
volume, following PR 182; OpenAI credentials use a project secret, following
PR 183. OpenCode persistence PR 185 and infra PR 66 were closed.

Runtime: https://github.com/StargazerBio/stargazer/pull/186
Dashboard: https://github.com/StargazerBio/infra/pull/67

## Implementation

- Install pinned Pi 1.7.0 as the terminal command pi. Preserve the existing
  Claude/OpenCode panel installation and configuration.
- Link ~/.pi/agent/sessions to .pi-sessions in the notebook volume after
  mounting it. Credentials stay outside the volume. No ACP index is needed.
- Ship Pi’s native MCP configuration for the existing local Stargazer server,
  with an hour per request.
- Dashboard Settings configures only OPENAI_API_KEY. Other providers use
  notebook-declared project secrets mapped to Pi’s environment variables.
  Preserve and normalize all Flyte secret declaration forms at launch.
- Keep the proxy, sockets, marimo config, OpenCode config and proxy tests
  identical to origin/main. No Pi ACP adapter, protocol translation, or
  compiled frontend patch belongs in this change.

Provider reference: https://docs.pi.dev/latest/providers

## Verification recipe: terminal Pi

### Sub-features

- T1: The terminal command starts Pi and completes a turn.
- T2: pi --continue resumes the same JSONL transcript in the notebook folder.
- T3: The real launch hook links the session directory and creates no ACP index.
- T4: Dashboard credentials remain private and notebook-declared provider
  secrets survive launch as environment variables.

### How to get to it (user POV)

Save an OpenAI API key in dashboard Settings. Open a notebook in edit mode,
open its terminal with Ctrl+`, and run pi. Use pi --continue or pi --resume
to resume a saved conversation.

### Driving it

Run the runtime hooks and infra unit suite. The terminal probe below runs
against the pinned installed Pi in a Linux image, with the current runtime
folder mounted read-only at /updated and a scratch directory at /probe.
That scratch directory supplies provider.py (below), pi-config/models.json
with two synthetic openai-completions models probe-one and probe-two at
http://127.0.0.1:19099/v1, pi-config/settings.json selecting probe/probe-one,
and workspace/pi-probe/probe.py, a minimal notebook. Use only synthetic keys.

```python
"""Exercise the terminal CLI and current launch hook without ACP."""
import json, os, shutil, socket, subprocess, tempfile, time
from pathlib import Path
root=Path(tempfile.mkdtemp(prefix='pi-terminal-'))
home=root/'home'; agent=home/'.pi/agent'; agent.mkdir(parents=True)
volume=root/'notebook'; volume.mkdir()
for name in ('models.json','settings.json'):
    shutil.copy('/probe/pi-config/'+name,agent/name)
shutil.copy('/probe/workspace/pi-probe/probe.py',volume/'probe.py')
bindir=root/'bin'; bindir.mkdir()
marimo=bindir/'marimo'
marimo.write_text('#!/bin/bash\ntest -L "$HOME/.claude/projects" && test -L "$HOME/.pi/agent/sessions" && test ! -e "$HOME/.pi/pi-acp" && echo "PASS: launch hook links only session directories"\n')
marimo.chmod(0o755)
env={**os.environ,'HOME':str(home),'SG_NOTEBOOK_MANIFEST':'test-volume','PATH':str(bindir)+':'+os.environ['PATH']}
script='MODE=edit; NOTEBOOK_PATH="$1/probe.py"; WORKDIR="$1"; WATCH=(); source <(sed -n "/^start_marimo() {/,/^}/p" /updated/launch-notebook.sh); start_marimo'
subprocess.run(['bash','-c',script,'probe',str(volume)],env=env,check=True)
server=subprocess.Popen(['python','/probe/provider.py'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
try:
    for _ in range(100):
        try:
            with socket.create_connection(('127.0.0.1',19099),timeout=.2):break
        except OSError:time.sleep(.05)
    for args in (['--print','Remember the word heron.'],['--continue','--print','Which word did I ask you to remember?']):
        result=subprocess.run(['pi',*args],cwd=volume,env=env,capture_output=True,text=True,timeout=40)
        assert result.returncode==0,(result.stdout,result.stderr)
        assert 'heron' in result.stdout,result.stdout
    files=list((volume/'.pi-sessions').rglob('*.jsonl'))
    assert len(files)==1,files
    entries=[json.loads(line) for line in files[0].read_text().splitlines()]
    assert sum(e.get('message',{}).get('role')=='user' for e in entries)==2
    assert not list(volume.rglob('auth.json'))
    print('PASS: terminal Pi continues the same persisted JSONL conversation; no ACP index or credentials in volume')
finally:
    server.terminate();server.wait()
```

The synthetic provider:

```python
"""Synthetic provider for the Pi integration drive; never calls a paid model."""
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path
import json, time
class Provider(BaseHTTPRequestHandler):
 def do_POST(self):
  body=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
  Path('/tmp/pi-provider-requests.jsonl').open('a').write(json.dumps(body)+'\n')
  messages=body.get('messages',[])
  content=' '.join(str(m.get('content','')) for m in messages if m.get('role')=='user')
  last=next((str(m.get('content','')) for m in reversed(messages) if m.get('role')=='user'),'')
  answer=('heron' if 'heron' in content else 'missing') if 'remember' in last.lower() or 'word' in last.lower() else 'Pi integration works.'
  if 'list tasks' in last.lower():
   if messages[-1].get('role')=='tool':
    answer='Stargazer tools returned successfully.'
    assert 'bwa' in json.dumps(messages[-1]) or 'haplotype' in json.dumps(messages[-1]),messages[-1]
   else:
    names=[t.get('function',{}).get('name') for t in body.get('tools',[])]
    if 'mcp__stargazer__list_tasks' in names:
     tool={'id':'call_probe','type':'function','function':{'name':'mcp__stargazer__list_tasks','arguments':'{}'}}
    elif 'codemode' in names:
     tool={'id':'call_mcp','type':'function','function':{'name':'codemode','arguments':json.dumps({'code':'text(await tools.mcp__stargazer__list_tasks({}));'})}}
    elif 'tool_search' in names and not any(m.get('role')=='tool' for m in messages):
     tool={'id':'call_search','type':'function','function':{'name':'tool_search','arguments':json.dumps({'query':'list_tasks'})}}
    else:
     answer='Tools seen: '+str(names)
  self.send_response(200); self.send_header('Content-Type','text/event-stream');self.end_headers()
  def emit(delta,finish=None):
   self.wfile.write(('data: '+json.dumps({'id':'chatcmpl-probe','object':'chat.completion.chunk','created':int(time.time()),'model':body.get('model'),'choices':[{'index':0,'delta':delta,'finish_reason':finish}]})+'\n\n').encode());self.wfile.flush()
  emit({'role':'assistant','content':''})
  if 'tool' in locals():emit({'tool_calls':[{'index':0,**tool}]});emit({},'tool_calls')
  else:emit({'content':answer});emit({},'stop')
  self.wfile.write(b'data: [DONE]\n\n');self.wfile.flush()
 def log_message(self,*args):pass
ThreadingHTTPServer(('0.0.0.0',19099),Provider).serve_forever()
```

### Evidence

- Runtime unit suite: 314 passed; commit hooks also check formatting and
  docs compilation. Infra’s full suite: 480 passed.
- Exact diff checks show proxy.py, sockets.html, marimo.toml,
  opencode.jsonc and test_proxy.py match origin/main.
- Terminal probe passed: the actual current start_marimo hook made the
  Claude and Pi session links without an ACP index. Pi then completed a turn
  and pi --continue recalled heron in the same JSONL file. The notebook
  folder held no auth.json. No paid model request was made.
- Infra tests cover private OpenAI key storage, owner checks, conditional
  secret injection, custom secret aliases, and string/single-Secret/list
  forms. Missing behaviors failed before implementation.
- Independent code review approved the final terminal-only scope.

### Limits and cleanup

The terminal smoke used the installed Pi from the earlier debug image with
the current launch script mounted; the full image has not been rebuilt after
this simplification. The earlier browser/ACP evidence describes an abandoned
approach and does not validate the final scope. A Union restart and real
provider authentication remain unverified because the browser needs the test
account’s GitHub sign-in. Test dashboards are stopped, the remote build was
aborted, and no live test runs remain. The terminal probe container removed
itself.

## Outcome

Merged in Stargazer PR 186 and infra PR 67 with no review comments or merge
follow-ups. Pi is terminal-only, saves sessions in the notebook volume, uses
the existing Stargazer MCP server and accepts the dashboard’s OpenAI key or
notebook-declared provider environment secrets. The marimo integration remains
unchanged. Both merged worktrees and local branches were removed; the main
checkouts are current. Saved subscription login is the separate user-requested
follow-up [[pi-auth-volume]], PR 187.

Related: [[board]], [[notebook-claude-sessions]], [[claude-token-secret]], [[agent-mcp]]
