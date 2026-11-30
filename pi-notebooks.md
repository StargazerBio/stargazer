---
title: Pi in notebook editors
status: review
priority: normal
created: 2026-11-29
pr: 186
---

Replace OpenCode with Pi in the notebook image and agent panel. User requested
closing Stargazer PR 185 and implementing the simpler approach of PRs 182
and 183. The companion infra OpenCode PR 66 is closed too.

## Plan

- Ship pinned Pi and the existing pi-acp adapter; register Pi in marimo’s fixed agent registry
  and transport table. Pi’s native MCP configuration connects to
  the pod’s Stargazer server with the existing hour-long request allowance.
- Link Pi’s session directory and ACP index into the notebook volume once
  mounted, beside Claude’s sessions. No custom checkpoint or restore code.
- Add an OpenAI API key to dashboard settings, as a project secret
  passed to notebook pods only when present, like Claude’s token. Other
  provider logins remain pod-local. Credentials stay outside the volume.
- Update runtime and infra docs and verify through the actual agent panel.

## Verification recipe: Pi notebook sessions

Pi sessions started in the panel or terminal survive a notebook pod restart.
Provider credentials arrive from project secrets, outside the notebook volume.

### Sub-features

- P1: Pi appears in marimo’s panel and completes a turn through ACP.
- P2: Model choice and transcript replay after a fresh process or pod.
- P3: Pi sees the Stargazer MCP tools.
- P4: Only the owner can set the provider key; a missing key never blocks launch.

### How to get to it (user POV)

Save an OpenAI key in dashboard settings. Edit a notebook, open Agents,
and select Pi. Close and reopen the notebook to resume the conversation.

### Driving it

Run runtime and infra unit suites. Build the Linux notebook image. Use a
synthetic OpenAI-compatible provider to drive an ACP turn, switch models,
restart the agent and replay its session. Open the marimo Agents panel in
Chrome and inspect the Pi entry and model picker. Check Pi’s native MCP tool
listing. If reachable, deploy the debug image to the Union test account,
restart a workspace notebook and confirm its transcript and session ID
survive the volume commit. Stop all apps started by verification.

### Gotchas

The ACP adapter stores its session index separately under ~/.pi/pi-acp, so
both that index and ~/.pi/agent/sessions must link into the notebook volume.
Pi’s native MCP config is shipped because pi-acp does not forward ACP MCP
server declarations. Marimo’s fixed agent registry requires a build-time
Pi registration in its warmed frontend as well as its runtime copy.


## Evidence so far

- New runtime provider-key test failed first with KeyError OPENROUTER_API_KEY.
- New infra tests failed first on absent pi_key launch input, absent pod
  argument, and accepting a visitor’s key. After implementation: runtime
  unit tier 315 passed; infra unit tier 476 passed.
- Pi 1.7.0 with pi-acp 0.0.35 opened an ACP session and returned both models
  and modes in marimo’s supported shape.
- Independent code review approved both diffs after correcting the full Pi
  frontend registration rather than only its menu label.

## Review evidence

Runtime PR: https://github.com/StargazerBio/stargazer/pull/186
Companion: https://github.com/StargazerBio/infra/pull/67

- The full repository hooks passed after adding the Pi-only model setter
  translation. A new two-agent test failed only for Pi before the fix and
  passed for both afterwards. Infra’s full suite passed 476 tests.
- Published amd64 image ghcr.io/stargazerbio/debug:pi-notebooks, digest
  sha256:9ad29d02686a2f79c025b7a401ad9fccf120a216f1e0cf5f7597881913bf8627.
- Through the real proxy WebSocket: synthetic provider turn, model switch,
  and a real Stargazer list_tasks call via Pi codemode succeeded. Pi listed
  all 11 Stargazer MCP tools.
- Recreated the Linux container with the same mounted notebook folder. The
  original session ID 01a22b61-c196-7261-afbe-6801361634b4 replayed its
  transcript, retained probe/probe-two, and answered heron from prior context.
  Pi’s terminal CLI resumed that same session and answered heron too.
- Stored JSONL entries, model change and ACP index checked directly in the
  notebook folder; no auth.json was stored there. Running the launch script’s
  actual start_marimo hook against an existing test folder produced all
  three expected symlinks.
- In the in-app browser: Pi appeared in the session menu and help command,
  connected under its own name, selected probe/probe-two, completed a turn
  and reloaded the original browser session with its model and transcript.
- Devbox dashboard Settings displayed Pi’s password field and unset status.
- Independent code review approved both diffs and the model setter fix.

### Verification limits and cleanup

The local sandbox server stalled during its websocket handshake. The browser
smoke therefore used the image’s pinned marimo directly without sandbox; the
ACP and fresh-container checks used the shipped proxy and agents. A Union
restart and real provider authentication remain unverified: the available
browser needed the test account’s GitHub sign-in. No user credential was
requested or used for the synthetic provider.

The hosted image-build run ubltv6b6hw7qptgkfffl in flytesnacks was aborted,
the u-pryce dashboard stopped, and live runs were empty in both projects.
The devbox dashboard is DESIRED_STATE_STOPPED. The local sg-pi-probe container
was removed.

### Synthetic provider used for the drive

Save this as provider.py in a scratch directory mounted at /probe, and start
it inside the test container alongside the normal launcher. Pi’s private
models.json defines probe/probe-one and probe/probe-two with the
openai-completions API at http://127.0.0.1:19099/v1 and a synthetic API key;
settings.json selects probe/probe-one. Mount only the notebook folder between
container recreations, and recreate the normal session/index links there.
The provider’s assertions check that the real MCP tool returned task names.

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

### ACP client used for the drive

Save as ws-probe.py. Run with the project’s pixi Python and arguments
ws://localhost:18085/__sg__/agent/pi, a scratch session-ID file, and new,
load or tools. The tools drive uses its own ID file. For container
recreation, reuse the first session-ID file and the mounted notebook folder.

```python
"""Drive the notebook proxy's actual ACP websocket, then reload its session."""
import asyncio, json, sys
from pathlib import Path
import websockets
async def main():
 url=sys.argv[1]; state_path=Path(sys.argv[2]); mode=sys.argv[3]
 async with websockets.connect(url,max_size=64*1024**2) as ws:
  events=[]
  async def call(id,method,params):
   await ws.send(json.dumps(dict(jsonrpc='2.0',id=id,method=method,params=params)))
   while True:
    obj=json.loads(await asyncio.wait_for(ws.recv(),90))
    if obj.get('method')=='session/update':events.append(obj['params']['update'])
    if obj.get('id')==id:
     assert 'error' not in obj,obj
     return obj.get('result',{})
  init=await call(1,'initialize',{'protocolVersion':1,'clientCapabilities':{},'clientInfo':{'name':'stargazer-probe','version':'1'}})
  print('agent:',init['agentInfo'],flush=True)
  if mode in ('new','tools'):
   session=await call(2,'session/new',{'cwd':'/workspace/pi-probe','mcpServers':[]})
   sid=session['sessionId'];state_path.write_text(sid)
   print('models:',session['models'],flush=True)
   await call(3,'session/set_model',{'sessionId':sid,'modelId':'probe/probe-two'})
   result=await call(4,'session/prompt',{'sessionId':sid,'prompt':[{'type':'text','text':('Please list tasks using Stargazer.' if mode=='tools' else 'Remember the word heron.')}]})
  else:
   sid=state_path.read_text();session=await call(2,'session/load',{'sessionId':sid,'cwd':'/workspace/pi-probe','mcpServers':[]})
   assert session['models']['currentModelId']=='probe/probe-two',session
   # Replay notifications may follow the load response; the next call drains them.
   result=await call(4,'session/prompt',{'sessionId':sid,'prompt':[{'type':'text','text':'Which word did I ask you to remember?'}]})
  assert result['stopReason']=='end_turn',result
  text=''.join(e.get('content',{}).get('text','') for e in events if e.get('sessionUpdate')=='agent_message_chunk')
  assert ('Stargazer tools returned successfully.' if mode=='tools' else 'heron') in text,events
  print('session:',sid,'mode:',mode,'text:',text,flush=True)
  print('PASS: turn and model persistence' if mode=='load' else 'PASS: turn and model switch',flush=True)
asyncio.run(main())
```

## OpenAI and custom provider environment follow-up

The user selected OpenAI as the sole dashboard provider, confirmed against
https://docs.pi.dev/latest/providers. Settings now stores OPENAI_API_KEY.
Pi inherits the notebook’s provider environment variables generically, with
Pinata and Flyte/Union service credentials filtered. Claude retains its
existing secret-suffix filtering. No other provider controls are added.

The launcher preserves notebook-declared secrets alongside the service and
OpenAI secrets. Flyte’s secrets_from_request normalizes its supported string,
single-Secret and list forms; tests reproduced their previous failure first.
The guide shows declaring a project secret as a provider environment variable.

Runtime credential/helper subprocess tests failed first and then passed (37
proxy tests); runtime commit hooks passed including the full unit suite and
docs compilation. Infra’s full suite passed 480 tests. A container using Pi
1.7.0 and the updated proxy mounted read-only discovered OpenAI and Anthropic
from synthetic environment credentials while the Union service key was
filtered. No paid provider request was made, no new full image was built for
this follow-up, and the temporary probe container removed itself. The earlier
debug image and browser evidence cover the unchanged session/ACP integration.
Independent review approved the environment changes and normalization fix.

Related: [[board]], [[notebook-claude-sessions]], [[claude-token-secret]], [[agent-mcp]]
