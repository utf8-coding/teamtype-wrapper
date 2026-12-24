// Run with node editor-events.cjs <compiled vscode-plugin>/out/extension.js.
// Only the VS Code event source and JSON-RPC transport are simulated.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const file = require('node:path').resolve(process.argv[2]);
const load = require('node:module').createRequire(file);
const api = {
  Position: class {constructor(line, character) {Object.assign(this, {line, character});}},
  Range: class {constructor(start, end) {Object.assign(this, {start, end});}},
  TextEdit: class {static replace(range, newText) {return {range, newText};}},
  WorkspaceEdit: class {set() {}},
  workspace: {textDocuments: []},
  window: {showErrorMessage(msg) {throw Error(msg);}},
};
const mock = key => key === 'vscode' ? api : key === './cursor' ? {} : load(key);
const source = fs.readFileSync(file, 'utf8');
const plugin = new Function('require', 'exports', source +
  `\nreturn {activateConfigForTextDocument, processUserClose, processUserEdit, processEditFromDaemon, processSelection, clients, Revision,
    mutex: typeof mutexes === 'undefined' ? mutex : {runExclusive: fn => Promise.all([...mutexes.values()].map(lock => lock.runExclusive(fn)))}};`)(mock, {});
const sent = [];
const client = {ot_states: {}, connection: {sendRequest(type, payload) {
  sent.push(payload); return Promise.resolve('success');
}}};
plugin.clients.push(client);
function buffer(uri, initial) {
  const doc = {uri, version: 1, value: initial, lineCount: 1,
    lineAt() {return {text: this.value};}, getText() {return this.value;},
    offsetAt(pos) {return pos.character;}, save() {emit(this, ''); this.saves = (this.saves || 0) + 1; return true;}};
  api.workspace.textDocuments.push(doc);
  client.ot_states[uri] = {document:doc,revision:new plugin.Revision(),content:[initial],text:initial,version:1};
  return doc;
}
function emit(doc, text) {
  const at = new api.Position(0, doc.value.length);
  if (text) {doc.value += text; doc.version++;}
  plugin.processUserEdit({document: doc, contentChanges: text ? [{range:new api.Range(at, at),text}] : []});
}
async function run(name, simulate, expected) {
  const doc = buffer('file:///' + name, 'a');
  const other = buffer(doc.uri + '-other', 'a');
  sent.length = 0;
  api.workspace.applyEdit = async () => simulate(doc,other);
  const point = new api.Position(0,1);
  await plugin.processEditFromDaemon(client,{uri:doc.uri,revision:0,
    delta:[{range:new api.Range(point,point),replacement:'BC'}]});
  await plugin.mutex.runExclusive(()=>{});
  assert.deepEqual(sent.map(op=>[op.uri === doc.uri ? 'self':'other',op.delta[0]?.replacement,op.revision]),expected,name);
  console.log('PASS',name);
}
async function faults() {
  const errors = [], failures=[];
  api.window.showErrorMessage = msg=>errors.push(msg);
  const check = (label, ok, detail) => {
    console.log(ok?'PASS':'FAIL', label,detail);
    if (!ok) failures.push(label);
  };
  const a = buffer('file:///lag','a');
  const b = buffer('file:///other','a');
  let ready;
  client.connection.sendRequest = (type,payload) => {
    if (type.method==='open') return new Promise(resolve=>{ready=resolve;});
    sent.push(payload);
    return Promise.resolve('success');
  };
  client.connection.sendNotification = ()=>{};
  delete client.ot_states[a.uri];
  plugin.activateConfigForTextDocument(client.name,a,client.directory);
  emit(a,'!');
  emit(b,'B');
  await new Promise(setImmediate);
  check('slow open in A should not stall B',sent.some(e=>e.uri===b.uri),`sent=${sent.length}`);
  ready('success');
  await plugin.mutex.runExclusive(()=>{});
  const c = buffer('file:///cursor','abc');
  emit(c,'X');
  const end = new api.Position(0,4);
  let problem;
  try { plugin.processSelection({textEditor:{document:c}, selections:[new api.Range(end,end)]}); }
  catch (err) { problem=err.message; }
  check('selection while input is queued',!problem,problem || 'ok');
  await plugin.mutex.runExclusive(()=>{});
  const d=buffer('file:///reject','start');
  let calls=0, accepted=0;
  let confirmed='start';
  const ids=[];
  client.connection.sendRequest = async (type,payload) => {
    ids.push(payload.operationId);
    if (++calls===1) throw Error('first edit rejected');
    const hash=require('node:crypto').createHash('sha256').update(confirmed).digest('hex');
    if (payload.baseHash!==undefined && payload.baseHash!==hash) throw Error('stale base');
    const [{range,replacement}]=payload.delta;
    confirmed=confirmed.slice(0,range.start.character)+replacement+confirmed.slice(range.end.character);
    accepted++;
    return 'success';
  };
  for (const ch of ['X','Y','Z']) {
    emit(d,ch);
    await plugin.mutex.runExclusive(()=>{});
    await new Promise(setImmediate);
  }
  check('recover after first rejection',confirmed==='startXYZ' && ids[0]===ids[1] && errors.length===1,
    `accepted=${accepted}/${calls}, confirmed=${confirmed}, errors=${errors.length}, saves=${d.saves||0}`);
  const e=buffer('file:///two-rejections','start');
  const attempts=[];
  const saved=[];
  client.connection.sendRequest=async (_,payload)=>{
    attempts.push(payload.operationId);
    if (attempts.length<=2) throw Error('rejected twice');
    const hash=require('node:crypto').createHash('sha256').update('start'+saved.join('')).digest('hex');
    if (payload.baseHash!==hash) throw Error('skipped a request');
    saved.push(payload.delta[0].replacement);
    return 'success';
  };
  emit(e,'a'); emit(e,'b'); emit(e,'c');
  await plugin.mutex.runExclusive(()=>{});
  await new Promise(setImmediate);
  check('do not skip a rejected edit with queued successors',
    saved.join('')==='abc' && new Set(attempts.slice(0,3)).size===1 && e.saves===1,
    `saved=${saved.join('')}, attempts=${attempts.length}`);
  if (failures.length) process.exitCode=1;
}
(async () => {
  if (process.argv.includes('--faults')) return faults();
  await run('cross-file', (a,b)=>{emit(b,'BC');emit(a,'BC');return true;}, [['other','BC',0]]);
  await run('save', (a,b)=>{b.value='aBC';emit(b,'');emit(a,'BC');return true;}, []);
  await run('split', a=>{emit(a,'B');emit(a,'C');return true;}, []);
  await run('combined', a=>{emit(a,'BC🙂');return true;}, [['self','🙂',1]]);
  await run('rejected', a=>{emit(a,'BC');return false;}, [['self','BC',0]]);
  await run('typing', a=>{emit(a,'BC');emit(a,'BC');return true;}, [['self','BC',1]]);
  await run('retry-OT', ()=>false, [['self',undefined,0]]);
  await run('unobserved-apply', ()=>true, [['self',undefined,0]]);
  const doc = buffer('file:///late', 'a');
  sent.length = 0;
  let opened, acknowledged;
  client.connection.sendRequest = (type, data) => {
    sent.push({method:type.method,...data});
    if (type.method === 'open') return new Promise(resolve=>{opened=resolve;});
    if (type.method === 'edit') return new Promise(resolve=>{acknowledged=resolve;});
    return Promise.resolve('success');
  };
  delete client.ot_states[doc.uri];
  plugin.activateConfigForTextDocument(client.name, doc, client.directory);
  emit(doc, 'x');
  opened('success');
  await plugin.mutex.runExclusive(()=>{});
  assert.equal(sent[1].baseHash,require('node:crypto').createHash('sha256').update('a').digest('hex'));
  assert.equal(doc.saves,undefined);
  acknowledged('success');
  await new Promise(setImmediate);
  assert.equal(doc.saves,1);
  emit(doc, 'x');
  plugin.processUserClose(doc);
  await new Promise(setImmediate);
  acknowledged('success');
  await plugin.mutex.runExclusive(()=>{});
  assert.deepEqual(sent.map(s=>s.method),['open','edit','edit','close']);
  assert.notEqual(sent[1].operationId,sent[2].operationId);
  console.log('PASS open, ack, distinct IDs, close');
  const old = buffer('file:///rapid', 'a');
  delete client.ot_states[old.uri];
  sent.length = 0;
  client.connection.sendRequest = (type, data) => {
    sent.push({method:type.method,...data});
    if (sent.length === 1) return new Promise(resolve=>{opened=resolve;});
    return Promise.resolve('success');
  };
  plugin.activateConfigForTextDocument(client.name,old,client.directory);
  plugin.processUserClose(old);
  api.workspace.textDocuments.pop();
  const state = client.ot_states[old.uri];
  const next = buffer(old.uri, 'a');
  client.ot_states[old.uri] = state;
  plugin.activateConfigForTextDocument(client.name,next,client.directory);
  emit(next,'DRAFT');
  opened('success');
  await plugin.mutex.runExclusive(()=>{});
  assert.deepEqual(sent.map(s=>s.method),['open','close','open','edit']);
  assert.equal(sent[2].content,'a');
  assert.equal(sent[3].delta[0].replacement,'DRAFT');
  console.log('PASS rapid reopen during handshake');
  const fault = buffer('file:///retry-save','a');
  const errors = [];
  api.window.showErrorMessage = s => errors.push(s);
  client.connection.sendRequest = async () => {throw Error('rejected');};
  emit(fault,'x');
  await plugin.mutex.runExclusive(()=>{});
  await new Promise(setImmediate);
  assert.equal(fault.saves,undefined);
  client.connection.sendRequest = async () => 'success';
  emit(fault,'y');
  await plugin.mutex.runExclusive(()=>{});
  await new Promise(setImmediate);
  assert.equal(fault.saves,1);
  assert.equal(errors.length,1);
  console.log('PASS later acknowledged save after rejection');
})().catch(error=>{console.error(error);process.exitCode=1;});
