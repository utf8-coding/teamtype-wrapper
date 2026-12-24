// This runs inside a real VS Code desktop. All files belong to the temporary share.
const vscode = require('vscode');
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const execFile = require('node:util').promisify(require('node:child_process').execFile);
const {setTimeout: delay} = require('node:timers/promises');
const {TT_TEST_ROOT:root, TT_TEST_RESULT:result, TT_TRACE:trace, TT_TEST_EXT:ext} = process.env;
const lag = Number(process.env.TT_TEST_LAG);
const record = line => fs.appendFileSync(result, line + '\n');
const disk = doc => fs.readFileSync(doc.fileName, 'utf8');
function allEvents() {
    if (!fs.existsSync(trace)) return [];
    return fs.readFileSync(trace,'utf8').trim().split('\n').filter(Boolean).map(s=>JSON.parse(s));
}
function events(name) {
    return allEvents().filter(e => e[2] === name && e[0] === 'from-editor');
}
async function eventually(check, what, max = 2400) {
    for (const until = Date.now()+max; Date.now()<until;) {
        if (check()) return;
        await delay(35);
    }
    throw Error(what);
}
async function open(name) {
    const doc = await vscode.workspace.openTextDocument(path.join(root,name));
    const editor = await vscode.window.showTextDocument(doc,{preview:false});
    if (process.env.TT_DIRECT==='1') {
        await eventually(()=>fs.readFileSync(process.env.TT_TEST_LOG,'utf8').includes('Editor #0 connected'), 'client not connected');
        await delay(300);
        return editor;
    }
    await eventually(()=>events(name).some(e=>e[1]==='open'),'no open request');
    const id=events(name).find(e=>e[1]==='open')[4];
    await eventually(()=>allEvents().some(e=>e[0]==='from-daemon' && e[4]===id),'open not acknowledged',5000);
    await delay(70);
    return editor;
}
async function remote(name, oldText, newText, id) {
    const script = 'from teamtype_wrapper import edit_file;import sys,os;print(edit_file(*sys.argv[1:4],operation_id=sys.argv[4],teamtype=os.environ["TT_TEST_BINARY"]))';
    await execFile('python3', ['-c',script,name,oldText,newText,id],{cwd:root});
}
async function agree(doc, text, settle = 0) {
    if (settle) await delay(settle);
    await eventually(()=>!doc.isDirty && doc.getText()===text && disk(doc)===text,'disk/buffer mismatch');
}
async function run(name, test) {
    const ed = await open(name);
    let error;
    try { await test(ed, ed.document); } catch(e) { error=e; }
    const reqs=events(name).filter(e=>e[1]==='edit');
    const doc=ed.document;
    const rpc=process.env.TT_DIRECT==='1'?'direct':`sent=${reqs.length} reloads=${reqs.filter(e=>e[3]).length}`;
    record(`${error?'FAIL':'PASS'} ${name} ${error?.message.slice(0,98)||''} buffer=${doc.getText().length} disk=${disk(doc).length} dirty=${doc.isDirty} ${rpc}`);
}
const type = text=>vscode.commands.executeCommand('type',{text});
exports.run = async () => {
    assert.equal(vscode.workspace.workspaceFolders[0].uri.fsPath,root);
    await vscode.extensions.getExtension(ext).activate();
    const count=Number(process.env.TT_TYPING);
    if (count) {
        await run('fast.txt',async (_,doc)=>{
            const chars=Array.from({length:count}, (_,i)=>String(i%10));
            for (const ch of chars) await type(ch);
            await agree(doc,chars.join('')+'a',400);
        });
        record('FINISHED');
        return;
    }
    const names=JSON.parse(process.env.TT_FILENAMES);
    if (names.length) {
        for (const name of names) {
            await run(name,async (_,doc)=>{
                const first=allEvents().length;
                await remote(name,'one','new',name);
                await delay(625);
                const notification=allEvents().slice(first).find(e=>e[0]==='from-daemon' && e[1]==='edit' && e[5].startsWith(name.split(/[^a-z]/)[0]));
                record(`URI ${name} opened=${events(name)[0][5]} notified=${notification?.[5]}`);
                assert.ok(doc.getText()==='new' && disk(doc)==='new','remote edit echoed or missed');
            });
            await vscode.commands.executeCommand('workbench.action.revertAndCloseActiveEditor');
        }
        record('FINISHED');
        return;
    }
    await run('lag.txt',async (_,doc)=>{
        await remote('lag.txt','seed','seed!','single');
        await agree(doc,'seed!',lag*2+550);
    });
    if (lag) {
        await vscode.commands.executeCommand('workbench.action.revertAndCloseActiveEditor');
        record('FINISHED');
        return;
    }
    await run('batch.txt',async (_,doc)=>{
        const other=(await open('other.txt')).document;
        await Promise.all(['batch.txt','other.txt'].map(name=>remote(name,'seed','seed+中🙂',name)));
        await agree(doc,'seed+中🙂',lag*3+600);
        await agree(other,'seed+中🙂');
    });
    await run('undo.txt',async (_,doc)=>{
        await type('🐈文'); await agree(doc,'🐈文begin');
        await vscode.commands.executeCommand('undo'); await agree(doc,'begin');
        await vscode.commands.executeCommand('redo'); await agree(doc,'🐈文begin');
    });
    await run('multi.txt',async (ed,doc)=>{
        ed.selections=[0,1].map(i=>new vscode.Selection(i,1,i,1));
        await type('🙂'); await agree(doc,'a🙂a\nb🙂b');
    });
    await run('lines.txt',async (ed,doc)=>{
        assert(await ed.edit(b=>b.insert(new vscode.Position(0,5),'\n文🙂\nend')));
        await agree(doc,'start\n文🙂\nend');
        assert(await ed.edit(b=>b.replace(new vscode.Range(0,3,2,1),'!')));
        await agree(doc,'sta!nd');
    });
    await run('fast.txt',async (_,doc)=>{
        const chars=Array.from('0123456789abcde'.repeat(4));
        for (const ch of chars) await type(ch);
        await agree(doc,chars.join('')+'a',250);
    });
    await run('paste.txt',async (ed,doc)=>{
        const value='段落-🚀\n'.repeat(4096);
        assert(await ed.edit(b=>b.insert(new vscode.Position(0,0),value)));
        await agree(doc,value+'sample');
    });
    await run('crlf.txt',async (ed,doc)=>{
        ed.selection=new vscode.Selection(1,2,1,2);
        await type('é'); await agree(doc,'alpha\r\nbeéta\r\n');
    });
    await run('跨文件 #1.txt',async (_,doc)=>{
        await remote('跨文件 #1.txt','one','new','uri');
        await agree(doc,'new',lag+550);
        await type('X'); await agree(doc,doc.getText());
    });
    await run('empty.txt',async (ed,doc)=>{
        assert(await ed.edit(b=>b.delete(new vscode.Range(0,0,0,4))));
        await agree(doc,'');
        assert.equal(events('empty.txt').filter(e=>e[1]==='edit').length,1,'clear generated extra edits');
    });
    await run('ignored.txt',async (_,doc)=>{
        await type('x'); await delay(200);
        assert.equal(events('ignored.txt').filter(e=>e[1]==='edit').length,0);
        assert.equal(disk(doc),'ignored');
        await doc.save();
    });
    await run('stale.txt',async (_,doc)=>{
        fs.writeFileSync(doc.fileName,'from-disk');
        await agree(doc,'from-disk',700);
        await type('!'); await agree(doc,doc.getText(),lag+450);
    });
    await delay(350);
    record('FINISHED');
};
