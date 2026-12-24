"""Run the VSIX against a real, isolated VS Code desktop and a disposable share."""

import argparse
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

from verify import Peer, repo

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('code', type=Path)
parser.add_argument('--binary', type=Path, default=repo / 'bin/durable/teamtype')
parser.add_argument('--extension', type=Path, help='unpacked extension, e.g. official 0.8.2')
parser.add_argument('--matrix', action='store_true')
parser.add_argument('--filenames', action='store_true', help='run the filename and URI cases alone')
parser.add_argument('--typing', type=int, help='isolate a burst of this many real type commands')
parser.add_argument('--direct', action='store_true', help='run the typing burst without the RPC recorder')
parser.add_argument('--lag-ms', type=int, default=0, help='delay notifications to VS Code in the test proxy')
args = parser.parse_args()
if args.direct and (not args.typing or args.lag_ms or args.filenames):
    parser.error('--direct requires --typing without --filenames or --lag-ms')
args.matrix = args.matrix or args.filenames or bool(args.typing)
binary = args.binary.resolve()
code = args.code.resolve()
with tempfile.TemporaryDirectory(prefix='tt-editor-') as scratch:
    root = Path(scratch)
    peer = Peer(root, binary, 'share')
    (peer.root / 'a.txt').write_text('a\n')
    (peer.root / 'b.txt').write_text('b\n')
    if args.extension:
        extension = args.extension.resolve()
    else:
        with zipfile.ZipFile(repo / 'bin/durable/teamtype-durable.vsix') as archive:
            archive.extractall(root)
        extension = root / 'extension'
    manifest = json.loads((extension / 'package.json').read_text())
    test = 'editor-matrix.cjs' if args.matrix else 'editor-smoke.cjs'
    if args.matrix:
        cases = [
            'plain.txt',
            '中文.txt',
            'has space.txt',
            'hash#mark.txt',
            'query?note.txt',
            'percent%25.txt',
            'plus+sign.txt',
            'a&b.txt',
            'comma,name.txt',
            'apostrophe\'s.txt',
        ]
        for name in cases:
            (peer.root / name).write_text('one')
        for name, text in {
            'undo.txt': 'begin',
            'multi.txt': 'aa\nbb',
            '跨文件 #1.txt': 'one',
            'crlf.txt': 'alpha\r\nbeta\r\n',
            'paste.txt': 'sample',
            'fast.txt': 'a',
            'empty.txt': 'full',
            'lag.txt': 'seed',
            'batch.txt': 'seed',
            'other.txt': 'seed',
            'stale.txt': 'zero',
            'lines.txt': 'start',
            'ignored.txt': 'ignored',
        }.items():
            (peer.root / name).write_bytes(text.encode())
        (peer.root / '.teamtypeignore').write_text('ignored.txt\n')
        settings = root / 'data/User/settings.json'
        settings.parent.mkdir(parents=True)
        client = (
            [str(binary), 'client']
            if args.direct
            else [sys.executable, str(repo / 'durable/editor-proxy.py'), str(binary), str(args.lag_ms)]
        )
        settings.write_text(
            json.dumps(
                {
                    'teamtype.configs': {'teamtype': {'rootMarkers': ['.teamtype'], 'cmd': client}},
                    'files.autoSave': 'off',
                    'editor.formatOnSave': False,
                    'editor.quickSuggestions': False,
                    'editor.wordBasedSuggestions': 'off',
                }
            )
        )
    env = {
        'HOME': str(root),
        'PATH': f"{binary.parent}:{os.environ['PATH']}",
        'XDG_CONFIG_HOME': str(root / 'config'),
        'XDG_CACHE_HOME': str(root / 'cache'),
        'XDG_DATA_HOME': str(root / 'data'),
        'TMPDIR': scratch,
        'LANG': 'C.UTF-8',
        'PYTHONPATH': str(repo / 'skill/teamtype-edit/scripts'),
        'TT_TEST_ROOT': str(peer.root),
        'TT_TEST_RESULT': str(root / 'result'),
        'TT_TEST_LOG': str(peer.log),
        'TT_TEST_EXT': manifest['publisher'] + '.' + manifest['name'],
        'TT_TRACE': str(root / 'trace'),
        'TT_FILENAMES': json.dumps(cases if args.filenames else []),
        'TT_TYPING': str(args.typing or 0),
        'TT_DIRECT': '1' if args.direct else '0',
        'MESA_SHADER_CACHE_DISABLE': 'true',
        'TT_TEST_BINARY': str(binary),
        'TT_TEST_LAG': str(args.lag_ms),
    }
    command = [
        str(code),
        '--disable-telemetry',
        '--disable-updates',
        '--disable-workspace-trust',
        '--disable-gpu',
        '--skip-welcome',
        '--skip-release-notes',
        '--no-sandbox',
        '--user-data-dir=' + str(root / 'data'),
        '--extensions-dir=' + str(root / 'extensions'),
        '--extensionDevelopmentPath=' + str(extension),
        '--extensionTestsPath=' + str(repo / 'durable' / test),
        str(peer.root),
    ]
    xvfb = shutil.which('xvfb-run')
    if xvfb:
        command = [xvfb, '-a', *command]
        env['PATH'] = str(Path(xvfb).parent) + ':' + env['PATH']
        env['LD_LIBRARY_PATH'] = os.environ.get('LD_LIBRARY_PATH', '')
    else:
        env['DISPLAY'] = os.environ['DISPLAY']
    try:
        peer.start()
        gui = subprocess.Popen(
            command,
            env=env,
            cwd=root,
            start_new_session=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )
        try:
            log = gui.communicate(timeout=125 if args.matrix else 50)[0]
        except subprocess.TimeoutExpired:
            os.killpg(gui.pid, signal.SIGTERM)
            log = gui.communicate(timeout=5)[0]
        if args.matrix and (root / 'result').is_file():
            print(env['TT_TEST_EXT'], 'lag-ms', args.lag_ms)
            print((root / 'result').read_text().strip())
            errors = []
            for f in (root / 'data/logs').rglob('exthost.log'):
                errors.extend(
                    line.split(' in string')[0][:150]
                    for line in f.read_text(errors='replace').splitlines()
                    if 'Could not convert' in line or 'undefined (reading' in line
                )
            print('extension host position errors', len(errors), errors[:2])
            if args.typing and peer.proc.poll() is not None:
                messages = (
                    [] if args.direct else [json.loads(s) for s in (root / 'trace').read_text().splitlines()]
                )
                ids = {m[4] for m in messages if m[:2] == ['from-editor', 'edit']}
                replies = sum(m[:2] == ['from-daemon', 'result'] and m[4] in ids for m in messages)
                print(
                    'CRASH',
                    peer.proc.returncode,
                    'journal',
                    (peer.state / 'pending-v1').is_file(),
                    'requests',
                    len(ids) if not args.direct else 'unobserved',
                    'replies',
                    replies if not args.direct else 'unobserved',
                )
                print(
                    [
                        s[:150]
                        for s in peer.log.read_text().splitlines()
                        if 'panicked' in s or 'file changed' in s
                    ]
                )
                peer.start()
                recovered = (peer.root / 'fast.txt').read_text()
                expected = ''.join(str(i % 10) for i in range(args.typing))
                print(
                    'recovery',
                    len(recovered),
                    'chars, acknowledged prefix intact',
                    recovered.startswith(expected[:replies]) if not args.direct else 'unobserved',
                    'full expected text',
                    recovered == expected + 'a',
                    'journal remains',
                    (peer.state / 'pending-v1').exists(),
                )
                peer.stop()
                raise SystemExit(1)
            if gui.returncode or 'FINISHED' not in (root / 'result').read_text():
                print('exit status', gui.returncode, peer.proc.poll())
                print(
                    'daemon diagnostics',
                    [
                        l[:184]
                        for l in peer.log.read_text(errors='replace').splitlines()
                        if any(
                            k in l
                            for k in [
                                'error',
                                'Error',
                                'panicked',
                                'Failed',
                                'commit Teamtype',
                                'file changed',
                            ]
                        )
                    ][-8:],
                )
                if (root / 'trace').is_file():
                    print('last messages', (root / 'trace').read_text().splitlines()[-6:])
                print('desktop', log.decode(errors='replace')[-600:])
                raise RuntimeError('VS Code matrix incomplete')
            peer.stop()
            if errors or 'FAIL ' in (root / 'result').read_text():
                raise SystemExit(1)
            raise SystemExit(0)
        if gui.returncode or not (root / 'result').exists():
            print(log.decode(errors='replace')[-2500:])
            print([(p.name, p.stat().st_size) for p in sorted(peer.root.glob('*.txt'))])
            print([line for line in peer.log.read_text().splitlines() if 'Editor' in line or 'Error' in line])
            raise RuntimeError('VS Code smoke test failed')
        peer.stop()
        print(
            'PASS VS Code desktop, two documents, Unicode typing, concurrent edits, retry, autosave, empty file'
        )
    finally:
        peer.close()
