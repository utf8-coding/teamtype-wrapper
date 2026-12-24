"""Use a disposable, scripted client process to vary RPC replies, timing and framing."""

import json
import os
import socket
import sys
import tempfile
import time
import unittest
from pathlib import Path

if __name__ != 'fixture':
    from verify import TeamtypeError, edit_file


def frame(value):
    data = json.dumps(value, ensure_ascii=False).encode()
    return f'Content-Length: {len(data)}\r\n\r\n'.encode() + data


def fixture():
    if sys.argv[-1] == '--version':
        print('teamtype 0.1.2_beta')
        return
    case = Path('case').read_text()
    stdin, stdout = sys.stdin.buffer, sys.stdout.buffer
    while line := stdin.readline():
        size = int(line.split(b':')[1])
        stdin.readline()
        req = json.loads(stdin.read(size))
        number, params = req['id'], req['params']
        with Path('requests').open('a') as log:
            print(req['method'], file=log)
        if case == 'drop-' + str(number):
            return
        if case == 'stall-' + str(number):
            time.sleep(5)
            return
        if number == 1 and case in ('bad-body', 'oversize', 'duplicate', 'array', 'null-error'):
            stdout.write(
                {
                    'bad-body': b'Content-Length: 4\r\n\r\nnope',
                    'oversize': b'Content-Length: 33554433\r\n\r\n',
                    'duplicate': b'Content-Length: 2\r\nContent-Length: 2\r\n\r\n{}',
                    'array': frame([]),
                    'null-error': frame({'id': 1, 'error': None}),
                }[case]
            )
            stdout.flush()
            return
        reply = frame({'jsonrpc': '2.0', 'id': number, 'result': 'success'})
        if number == 4 and case in ('stale', 'concurrent', 'other'):
            point = {'line': 0, 'character': 0}
            notification = {
                'uri': params['uri'] + ('-other' if case == 'other' else ''),
                'revision': 0 if case == 'stale' else 1,
                'delta': [{'range': {'start': point, 'end': point}, 'replacement': '中文🙂'}],
            }
            reply = frame({'jsonrpc': '2.0', 'method': 'edit', 'params': notification}) + reply
        if case == 'split':
            for byte in reply:
                stdout.write(bytes([byte]))
                stdout.flush()
        else:
            stdout.write(reply)
            stdout.flush()


class Framing(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix='tt-protocol-')
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        (self.root / '.teamtype').mkdir(mode=0o700)
        marker = socket.socket(socket.AF_UNIX)
        self.addCleanup(marker.close)
        marker.bind(str(self.root / '.teamtype/socket'))
        (self.root / 'file').write_text('anchor')
        self.binary = self.root / 'teamtype'
        self.binary.write_text(
            f'#!{sys.executable}\nimport runpy\nrunpy.run_path({str(Path(__file__).resolve())!r},run_name="fixture")\n'
        )
        self.binary.chmod(0o700)

    def probe(self, case, status, keyed=False):
        (self.root / 'case').write_text(case)
        (self.root / 'requests').write_text('')
        try:
            result = edit_file(
                'file',
                'anchor',
                'text',
                root=self.root,
                teamtype=self.binary,
                timeout=0.6,
                operation_id='key' if keyed else None,
            )['status']
        except TeamtypeError as err:
            result = err.code
        self.assertEqual(result, status, case)
        if keyed:
            self.assertEqual((self.root / 'requests').read_text().splitlines(), ['replaceOnce'])

    def test_timing(self):
        for index, status in [
            (1, 'disconnected'),
            (3, 'result_unknown'),
            (4, 'applied_check_failed'),
            (5, 'applied'),
        ]:
            with self.subTest(step=index):
                self.probe(f'drop-{index}', status)
        with self.subTest(step='timeout'):
            self.probe('stall-1', 'result_unknown', True)
        with self.subTest(step='timeout after edit'):
            self.probe('stall-4', 'applied_check_failed')

    def test_remote_notifications(self):
        for case in ['stale', 'other', 'split', 'concurrent']:
            with self.subTest(case=case):
                self.probe(case, 'applied_with_concurrent_changes' if case == 'concurrent' else 'applied')

    def test_invalid_response(self):
        for case in ['bad-body', 'oversize', 'duplicate', 'array', 'null-error']:
            with self.subTest(case=case):
                self.probe(case, 'protocol_error')


if __name__ == 'fixture':
    fixture()
elif __name__ == '__main__':
    os.umask(0o077)
    unittest.main(verbosity=2)
