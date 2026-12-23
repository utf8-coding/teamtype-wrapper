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
  '\nreturn {activateConfigForTextDocument, processUserClose, processUserEdit, processEditFromDaemon, clients, mutex, Revision};')(mock, {});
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
(async () => {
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
  await plugin.mutex.runExclusive(()=>{});
  assert.deepEqual(sent.map(s=>s.method),['open','edit','edit','close']);
  assert.notEqual(sent[1].operationId,sent[2].operationId);
  acknowledged('success');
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
