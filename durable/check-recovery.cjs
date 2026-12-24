// Independently verify the original change IDs and both branches after recovery.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const A = require('@automerge/automerge');
const args = process.argv.slice(2);
const mode = ['saved', 'independent', 'intermediate'].includes(args[0]) ? args.shift() : null;
const [offlineText, mergedText] = mode === 'intermediate' ? args.splice(0, 2) : [];
const docs = args.map(file => A.load(fs.readFileSync(file)));
const text = doc => doc.files['probe.txt'];
const ids = doc => A.getAllChanges(doc).map(change => A.decodeChange(change).hash);
if (mode) {
  const [remote, final] = docs;
  const remoteHeads = A.getHeads(remote);
  const changes = ids(final);
  assert.equal(text(A.view(final, remoteHeads)), mode === 'intermediate' ? 'anchor?!\n' : 'anchor!\n');
  for (const id of ids(remote)) assert.ok(changes.includes(id), `lost ${id}`);
  const heads = A.getHeads(final);
  assert.equal(heads.length, mode === 'saved' ? 1 : 2);
  const offline = heads.find(head => !remoteHeads.includes(head));
  assert.equal(text(A.view(final, [offline])), offlineText ?? 'external\nanchor!\n');
  assert.equal(text(final), mergedText ?? (mode === 'saved' ? 'external\nanchor!\n' : 'external\nanchor!!\n'));
  console.log('PASS Automerge', mode, heads.length, 'heads');
  return;
}
if (docs.length === 4) {
  const [root, ...branches] = docs;
  const original = new Set(branches.flatMap(ids));
  assert.equal(original.size, ids(root).length + 120);
  let expected;
  for (const order of [[0,1,2], [2,0,1], [1,2,0]]) {
    let merged = A.clone(root);
    for (const index of order) merged = A.merge(merged, branches[index]);
    assert.deepEqual(new Set(ids(merged)), original);
    assert.equal(A.getHeads(merged).length, 3);
    const lines = text(merged).split('\n');
    assert.equal(lines.filter(line => line === 'same🙂').length, 3);
    for (const branch of 'ABC') {
      for (let i = 1; i < 40; i++) {
        const key = `${branch}-${String(i).padStart(2,'0')}`;
        assert.equal(lines.filter(line => line === key).length, 1, key);
      }
    }
    assert.equal(lines[0], 'START');
    assert.deepEqual(lines.slice(-3), ['共同位置', 'END', '']);
    expected ??= text(merged);
    assert.equal(text(merged), expected);
  }
  console.log('PASS 120 original changes, three identical inserts and three merge orders');
  return;
}
assert.equal(docs.length, 3);
const [initial, committed, recovered] = docs;
const recoveredIds = new Set(ids(recovered));
for (const hash of ids(committed)) assert.ok(recoveredIds.has(hash), `lost change ${hash}`);
assert.equal(text(A.view(recovered, A.getHeads(initial))), 'anchor\n');
assert.equal(text(A.view(recovered, A.getHeads(committed))), 'anchor!\n');
const heads = A.getHeads(recovered);
assert.equal(heads.length, 2);
assert.deepEqual(heads.map(head => text(A.view(recovered, [head]))).sort(), ['anchor!\n', 'external\nanchor\n']);
assert.equal(text(recovered), 'external\nanchor!\n');
console.log('PASS original Automerge IDs, confirmed and offline branches, merged text');
