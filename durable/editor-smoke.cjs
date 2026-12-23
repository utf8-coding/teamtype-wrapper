// Executed by an isolated VS Code extension host with a disposable workspace.
const vscode = require('vscode');
const fs = require('node:fs');
const {execFile} = require('node:child_process');
const {promisify} = require('node:util');
const {setTimeout: delay} = require('node:timers/promises');
const assert = require('node:assert/strict');
const path = require('node:path');

async function eventually(ok, description) {
    for (let n = 0; n < 160; n++) {
        if (ok()) return;
        await delay(50);
    }
    throw Error(description);
}

exports.run = async function () {
    const root = process.env.TT_TEST_ROOT;
    assert.equal(vscode.workspace.workspaceFolders[0].uri.fsPath, root);
    const ext = vscode.extensions.getExtension('local-teamtype.teamtype');
    await ext.activate();
    const docs = await Promise.all(['a.txt','b.txt'].map(file => vscode.workspace.openTextDocument(path.join(root, file))));
    const editor = await vscode.window.showTextDocument(docs[0]);
    const [a, b] = docs;
    await eventually(() => fs.readFileSync(process.env.TT_TEST_LOG, 'utf8').includes('Editor #0 connected'), 'plugin client never connected');
    await delay(200);
    const type = async value => {
        editor.selection = new vscode.Selection(0, a.lineAt(0).text.length, 0, a.lineAt(0).text.length);
        await vscode.commands.executeCommand('type', {text:value});
    };
    await type('🙂');
    await type('🙂');
    await eventually(() => !a.isDirty && fs.readFileSync(a.fileName,'utf8') === 'a🙂🙂\n', 'local changes not saved');
    async function external(file, oldText, newText, key) {
        const script = 'from teamtype_wrapper import edit_file; import sys; print(edit_file(*sys.argv[1:4],operation_id=sys.argv[4]))';
        const {stdout} = await promisify(execFile)('python3', ['-c',script,file,oldText,newText,key], {cwd:root});
        return stdout;
    }
    await Promise.all([external('a.txt','a','aBC','a1'),external('b.txt','b','bBC','b1')]);
    await eventually(() => a.getText() === 'aBC🙂🙂\n' && b.getText() === 'bBC\n', 'remote edits not applied to both buffers');
    assert.match(await external('a.txt','a','aBC','a1'), /already_applied/);
    await type('BC');
    await eventually(() => !a.isDirty && fs.readFileSync(a.fileName,'utf8') === 'aBC🙂🙂BC\n', 'typing after remote edit failed');
    await delay(600);
    assert.equal(a.getText(), 'aBC🙂🙂BC\n');
    assert.equal(b.getText(), 'bBC\n');
    assert.equal(fs.readFileSync(b.fileName,'utf8'), b.getText());
    assert.equal(fs.readFileSync(a.fileName,'utf8'), a.getText());
    await editor.edit(edit => edit.delete(new vscode.Range(a.positionAt(0), a.positionAt(a.getText().length))));
    await eventually(() => !a.isDirty && fs.readFileSync(a.fileName,'utf8') === '', 'clearing the document did not save');
    assert.equal(a.getText(), '');
    fs.writeFileSync(process.env.TT_TEST_RESULT,'PASS');
};
