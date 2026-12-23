"""Run the VSIX against a real, isolated VS Code desktop and a disposable share."""
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

from verify import Peer, repo

binary = repo / 'bin/durable/teamtype'
code = Path(sys.argv[1]).resolve()
with tempfile.TemporaryDirectory(prefix='tt-editor-') as scratch:
    root = Path(scratch)
    peer = Peer(root, binary, 'share')
    (peer.root / 'a.txt').write_text('a\n')
    (peer.root / 'b.txt').write_text('b\n')
    with zipfile.ZipFile(binary.parent / 'teamtype-durable.vsix') as archive:
        archive.extractall(root)
    env = dict(HOME=str(root), PATH=f"{binary.parent}:{os.environ['PATH']}",
               XDG_CONFIG_HOME=str(root / 'config'), XDG_CACHE_HOME=str(root / 'cache'),
               XDG_DATA_HOME=str(root / 'data'), TMPDIR=scratch, LANG='C.UTF-8',
               PYTHONPATH=str(repo / 'skill/teamtype-edit/scripts'),
               TT_TEST_ROOT=str(peer.root), TT_TEST_RESULT=str(root / 'result'), TT_TEST_LOG=str(peer.log))
    command = [str(code), '--disable-telemetry', '--disable-updates', '--disable-workspace-trust',
               '--disable-gpu', '--skip-welcome', '--skip-release-notes', '--no-sandbox',
               '--user-data-dir=' + str(root / 'data'), '--extensions-dir=' + str(root / 'extensions'),
               '--extensionDevelopmentPath=' + str(root / 'extension'),
               '--extensionTestsPath=' + str(repo / 'durable/editor-smoke.cjs'), str(peer.root)]
    xvfb = shutil.which('xvfb-run')
    if xvfb:
        command = [xvfb, '-a', *command]
        env['PATH'] = str(Path(xvfb).parent) + ':' + env['PATH']
        env['LD_LIBRARY_PATH'] = os.environ.get('LD_LIBRARY_PATH', '')
    else:
        env['DISPLAY'] = os.environ['DISPLAY']
    try:
        peer.start()
        gui = subprocess.Popen(command, env=env, cwd=root, start_new_session=True,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        try:
            log = gui.communicate(timeout=50)[0]
        except subprocess.TimeoutExpired:
            os.killpg(gui.pid, signal.SIGTERM)
            log = gui.communicate(timeout=5)[0]
        if gui.returncode or not (root / 'result').exists():
            print(log.decode(errors='replace')[-2500:])
            print([p.read_text() for p in sorted(peer.root.glob('*.txt'))])
            print([line for line in peer.log.read_text().splitlines() if 'Editor' in line or 'Error' in line])
            raise RuntimeError('VS Code smoke test failed')
        peer.stop()
        print('PASS VS Code desktop, two documents, Unicode typing, concurrent edits, retry, autosave, empty file')
    finally:
        peer.close()
