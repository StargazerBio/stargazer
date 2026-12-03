const fs = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const source = fs.readFileSync(process.argv[2], 'utf8').match(/<script>([\s\S]*)<\/script>/)[1];
(async () => {
  let responseId = '__SG_INSTANCE__', ok = true, callback, reloads = 0;
  const banners = [];
  const context = {
    EventTarget, Event, MessageEvent, URL, Symbol, DOMException,
    setInterval(fn) { callback = fn; }, setTimeout, clearTimeout,
    fetch: async () => ({ok, headers: new Map([['content-type', 'application/json']]), json: async () => ({instance:responseId})}),
    location: {protocol:'https:', host:'notebook.test', hostname:'notebook.test', href:'https://notebook.test/', reload(){reloads++;}},
    document: {hidden:false, addEventListener(){}, body:{appendChild(node){banners.push(node);}}, createElement(){return {style:{}, setAttribute(){}, append(...children){this.children=children;}};}},
    window: {WebSocket: class {}},
  };
  vm.runInNewContext(source, context);
  await callback();
  assert.equal(banners.length, 0);
  ok = false; responseId = 'new-server';
  await callback();
  assert.equal(banners.length, 0, 'authentication failure is not a restart');
  ok = true;
  await callback(); await callback();
  assert.equal(banners.length, 1);
  assert.match(banners[0].children[0].textContent, /Copy any unsaved edits/);
  assert.equal(reloads, 0, 'unsaved edits must not be discarded automatically');
  banners[0].children[1].onclick();
  assert.equal(reloads, 1);
  console.log('PASS: stable server, authentication failure, restart, one prompt, manual reload');
})();
