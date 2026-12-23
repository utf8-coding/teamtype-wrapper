// Independently decode the two histories after the mixed-version test.
const assert = require('node:assert/strict');
const A = require('@automerge/automerge');
const fs = require('node:fs');
function changes(path) {
  const backend = A.getBackend(A.load(fs.readFileSync(path)));
  const id = backend.getWithType(backend.getWithType('_root', 'files')[1], 'probe.txt')[1];
  assert.equal(backend.text(id), 'Start.\nThe writer added this line once.\n');
  return backend.getChangesMeta([]).filter(({hash}) =>
    backend.getDecodedChangeByHash(hash).ops.some(op => op.obj === id && op.action === 'set')
  ).map(({hash}) => hash).sort();
}
const [a,b] = process.argv.slice(2).map(changes);
assert.equal(a.length, 2); // initial content and one insertion
assert.deepEqual(a,b);
console.log('PASS identical Automerge changes', a.map(s=>s.slice(0,12)));
