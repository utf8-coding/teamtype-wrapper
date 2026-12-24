"""Content integrity checks with disposable shares, including seeded editor input."""

import argparse
import fcntl
import hashlib
import json
import os
import platform
import random
import signal
import socket
import subprocess
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from verify import Peer, TeamtypeError, edit_file, read_file, wait_for


def position(text, i):
    return {'line': text.count('\n', 0, i), 'character': i - text.rfind('\n', 0, i) - 1}


def edit(text, start, end, value, key, revision=0):
    return {
        'operationId': key,
        'revision': revision,
        'baseHash': hashlib.sha256(text.encode()).hexdigest(),
        'delta': [
            {'range': {'start': position(text, start), 'end': position(text, end)}, 'replacement': value}
        ],
    }


class Contents(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory(prefix='tt-files-')
        self.addCleanup(scratch.cleanup)
        self.tmp = Path(scratch.name)
        self.p = Peer(self.tmp, args.binary, 'share')
        self.addCleanup(self.p.close)
        self.p.path.write_text('anchor\n')

    def submit(self, filename, old, new, key=None):
        return edit_file(filename, old, new, root=self.p.root, teamtype=str(args.binary), operation_id=key)[
            'status'
        ]

    def test_random_edits_crash_and_replay(self):
        p = self.p
        rng = random.Random(args.seed)
        oracle = p.path.read_text()
        p.start()
        for epoch in range(4):
            with p.rpc() as call:
                for index in range(args.steps):
                    start = rng.randrange(len(oracle) + 1)
                    end = min(len(oracle), start + rng.randrange(8))
                    value = ''.join(
                        rng.choices(
                            ['中', 'z', '🙂', '\n', ' ', 'e\u0301', '\t', '\\', '👩‍💻'], k=rng.randrange(1, 9)
                        )
                    )
                    req = edit(oracle, start, end, value, f'{epoch}-{index}')
                    result = call('edit', **req)
                    self.assertEqual(result.get('result'), 'success', (epoch, index, result))
                    oracle = oracle[:start] + value + oracle[end:]
                    self.assertEqual(p.path.read_bytes(), oracle.encode(), (epoch, index))
                    if index % 7 == 0:
                        self.assertEqual(call('edit', **req).get('result'), 'already_applied')
                        self.assertEqual(p.path.read_bytes(), oracle.encode())
            p.stop(signal.SIGKILL if epoch % 2 else signal.SIGTERM)
            p.start()
            self.assertEqual(p.path.read_bytes(), oracle.encode())
            with p.rpc() as call:
                self.assertEqual(call('edit', **req).get('result'), 'already_applied')

    def test_independent_editors_same_position(self):
        p = self.p
        p.start()
        with p.rpc() as first, p.rpc() as second:
            for call, key in [(first, 'one'), (second, 'two')]:
                self.assertEqual(call('edit', **edit('anchor\n', 3, 3, '中🙂', key)).get('result'), 'success')
        self.assertEqual(p.path.read_text(), 'anc中🙂中🙂hor\n')

    def test_editor_dies_before_saving_remote_change(self):
        p = self.p
        p.start()
        initial = self.tmp / 'initial.am'
        committed = self.tmp / 'committed.am'
        initial.write_bytes(p.history.read_bytes())
        with p.rpc():
            self.assertEqual(p.replace('remote'), 'applied')
            self.assertEqual(p.path.read_text(), 'anchor\n')
            committed.write_bytes(p.history.read_bytes())
            p.stop(signal.SIGKILL)
        p.path.write_text('external\nanchor\n')
        p.start()
        self.assertEqual(p.path.read_text(), 'external\nanchor!\n')
        if os.environ.get('CHECK_AUTOMERGE'):
            check = Path(__file__).with_name('check-recovery.cjs')
            subprocess.run(['node', check, initial, committed, p.history], check=True)
        self.assertEqual(p.replace('remote'), 'already_applied')
        p.stop(signal.SIGKILL)
        p.start()
        self.assertEqual(p.path.read_text(), 'external\nanchor!\n')

    def test_editor_dies_before_saving_local_input(self):
        p = self.p
        p.start()
        with p.rpc() as call:
            req = edit('anchor\n', 6, 6, '!', 'local') | {'saveEmpty': True}
            self.assertEqual(call('edit', **req)['result'], 'success')
            p.stop(signal.SIGKILL)
        p.path.write_text('external\nanchor\n')
        p.start()
        self.assertEqual(p.path.read_text(), 'external\nanchor!\n')
        with p.rpc() as call:
            self.assertEqual(call('edit', **req)['result'], 'already_applied')

    @unittest.skipUnless(os.environ.get('CHECK_AUTOMERGE'), 'requires @automerge/automerge')
    def test_three_offline_histories(self):
        initial = 'START\n共同位置\nEND\n'
        self.p.path.write_text(initial)
        self.p.start()
        self.p.stop()
        histories = []
        for branch in 'ABC':
            with closing(Peer(self.tmp / branch, args.binary, 'share')) as peer:
                peer.history.write_bytes(self.p.history.read_bytes())
                peer.path.write_text(initial)
                peer.start()
                for epoch in range(4):
                    with peer.rpc() as call:
                        for offset in range(10):
                            index = epoch * 10 + offset
                            key = f'{branch}-{index:02d}'
                            value = ('same🙂' if index == 0 else key) + '\n'
                            req = edit(peer.path.read_text(), 6, 6, value, key)
                            self.assertEqual(call('edit', **req)['result'], 'success')
                            self.assertEqual(call('edit', **req)['result'], 'already_applied')
                    peer.stop(signal.SIGKILL)
                    peer.start()
                peer.stop()
                histories.append(peer.history)
        check = Path(__file__).with_name('check-recovery.cjs')
        subprocess.run(['node', check, self.p.history, *histories], check=True)

    def test_editor_saves_before_offline_edit(self):
        p = self.p
        p.start()
        with p.rpc() as call:
            self.assertEqual(p.replace('remote'), 'applied')
            p.path.write_text('anchor!\n')
            self.assertEqual(call('cursor', ranges=[])['result'], 'success')
            p.stop(signal.SIGKILL)
        p.path.write_text('external\nanchor!\n')
        p.start()
        self.assertEqual(p.path.read_text(), 'external\nanchor!\n')

    def check_interrupted_save(self, saved):
        p = self.p
        p.start()
        with p.rpc():
            self.assertEqual(p.replace('remote'), 'applied')
            committed = self.tmp / 'remote.am'
            committed.write_bytes(p.history.read_bytes())
            if saved:
                p.path.write_text('anchor!\n')
            # No cursor, close or watcher debounce period between write and kill.
            p.stop(signal.SIGKILL)
        # Identical restart bytes: in one history the offline user typed the !
        # independently; in the other they only added the first line.
        p.path.write_text('external\nanchor!\n')
        expected = 'external\nanchor!\n' if saved else 'external\nanchor!!\n'
        p.start()
        self.assertEqual(p.path.read_text(), expected)
        self.assertEqual(p.replace('remote'), 'already_applied')
        p.stop(signal.SIGKILL)
        p.start()
        self.assertEqual(p.path.read_text(), expected)
        if os.environ.get('CHECK_AUTOMERGE'):
            check = Path(__file__).with_name('check-recovery.cjs')
            mode = 'saved' if saved else 'independent'
            subprocess.run(['node', check, mode, committed, p.history], check=True)

    def test_saved_immediately_before_kill(self):
        self.check_interrupted_save(True)

    def test_independent_offline_insert_after_kill(self):
        self.check_interrupted_save(False)

    @unittest.skipUnless(platform.system() == 'Linux', 'requires Linux process control')
    def test_late_observer_does_not_swallow_identical_offline_insert(self):
        self.check_delayed_observer(restart_while_stopped=False)

    @unittest.skipUnless(platform.system() == 'Linux', 'requires Linux process control')
    def test_frozen_observer_does_not_block_restart(self):
        self.check_delayed_observer(restart_while_stopped=True)

    def check_delayed_observer(self, restart_while_stopped):
        p = self.p
        p.start()
        with p.rpc():
            self.assertEqual(p.replace('remote'), 'applied')
            threads = Path('/proc', str(p.proc.pid), 'task')
            children = {pid for f in threads.glob('*/children') for pid in f.read_text().split()}
            self.assertEqual(len(children), 1)
            helper = Path('/proc', children.pop())
            self.assertIn(b'--record-editor-exit-v1', (helper / 'cmdline').read_bytes())
            os.kill(int(helper.name), signal.SIGSTOP)
            try:
                wait_for(lambda: (helper / 'stat').read_text().split()[2] == 'T', 'helper descheduled')
                p.stop(signal.SIGKILL)
                if restart_while_stopped:
                    p.path.write_text('offline\nanchor\n')
                    p.start()
                else:
                    p.path.write_text('anchor!\n')
            finally:
                os.kill(int(helper.name), signal.SIGCONT)
        if not restart_while_stopped:
            p.start()
        self.assertEqual(p.path.read_text(), 'offline\nanchor!\n' if restart_while_stopped else 'anchor!!\n')
        self.assertEqual(p.replace('remote'), 'already_applied')

    def test_saved_intermediate_version(self):
        self.check_intermediate_version('external\nanchor!\n', 'external\nanchor?!\n')

    def test_intermediate_save_then_external_edit_and_close(self):
        p = self.p
        p.start()
        with p.rpc() as call:
            self.assertEqual(p.replace('first'), 'applied')
            self.assertEqual(p.replace('second', 'anchor?'), 'applied')
            p.path.write_text('anchor!\n')
            self.assertEqual(call('cursor', ranges=[])['result'], 'success')
            p.path.write_text('external\nanchor!\n')
            self.assertEqual(call('close')['result'], 'success')
        self.assertEqual(p.path.read_text(), 'external\nanchor?!\n')
        p.stop(signal.SIGKILL)
        p.start()
        self.assertEqual(p.path.read_text(), 'external\nanchor?!\n')

    def test_offline_undo_of_saved_intermediate_version(self):
        self.check_intermediate_version('anchor\n', 'anchor?\n')

    def test_independent_offline_edit_matches_latest(self):
        self.check_intermediate_version('anchor?!\n', 'anchor??!\n')

    def test_independent_offline_edit_matches_intermediate(self):
        # Two concurrent branches can sort in either actor order.
        self.check_intermediate_version('anchor!\n', ('anchor!?!\n', 'anchor?!!\n'), saved='anchor\n')

    def check_intermediate_version(self, offline, expected, saved='anchor!\n'):
        p = self.p
        p.start()
        with p.rpc():
            self.assertEqual(p.replace('first'), 'applied')
            self.assertEqual(p.replace('second', 'anchor?'), 'applied')
            committed = self.tmp / 'both.am'
            committed.write_bytes(p.history.read_bytes())
            swap = p.root / 'pending~'
            swap.write_text(saved)
            swap.replace(p.path)
            p.stop(signal.SIGKILL)
        p.path.write_text(offline)
        p.start()
        result = p.path.read_text()
        if isinstance(expected, tuple):
            self.assertIn(result, expected)
        else:
            self.assertEqual(result, expected)
        self.assertEqual(p.replace('first'), 'already_applied')
        self.assertEqual(p.replace('second', 'anchor?'), 'already_applied')
        p.stop(signal.SIGKILL)
        p.start()
        self.assertEqual(p.path.read_text(), result)
        if os.environ.get('CHECK_AUTOMERGE'):
            check = Path(__file__).with_name('check-recovery.cjs')
            subprocess.run(['node', check, 'intermediate', offline, result, committed, p.history], check=True)

    def test_unusable_exit_record_keeps_offline_branch(self):
        p = self.p
        p.start()
        with p.rpc():
            self.assertEqual(p.replace('remote'), 'applied')
            p.path.write_text('anchor!\n')
            p.stop(signal.SIGKILL)
        with (p.state / 'editor-exit-v1').open('r+b') as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            f.truncate(7)
        p.path.write_text('external\nanchor\n')
        p.start()
        self.assertEqual(p.path.read_text(), 'external\nanchor!\n')

    def test_last_editor_disconnects(self):
        p = self.p
        p.start()
        with p.rpc():
            with p.rpc():
                self.assertEqual(p.replace('remote'), 'applied')
            self.assertEqual(p.path.read_text(), 'anchor\n')
        wait_for(lambda: p.path.read_text() == 'anchor!\n', 'editor disconnect')
        self.assertEqual(p.replace('remote'), 'already_applied')

    def test_retry_after_file_removed(self):
        p = self.p
        p.start()
        self.assertEqual(p.replace('done'), 'applied')
        p.path.unlink()
        self.assertEqual(p.replace('done'), 'already_applied')
        self.assertFalse(p.path.exists())

    def test_script_boundaries(self):
        p = self.p
        for name, data in [
            ('ambiguous', b'aaaa'),
            ('crlf', b'a\r\n'),
            ('bad', b'\xff'),
            ('nul', b'a\0b'),
            ('large', b'a' * (2 * 1024 * 1024 + 1)),
        ]:
            (p.root / name).write_bytes(data)
        p.start()
        for name, code in [
            ('ambiguous', 'ambiguous_match'),
            ('crlf', 'unsupported_text'),
            ('bad', 'unsupported_text'),
            ('nul', 'unsupported_text'),
            ('large', 'unsupported_text'),
        ]:
            with self.subTest(name=name):
                before = (p.root / name).read_bytes()
                with self.assertRaises(TeamtypeError) as e:
                    self.submit(name, 'aa' if name == 'ambiguous' else 'a', 'b', 'case-' + name)
                self.assertEqual(e.exception.code, code)
                self.assertEqual((p.root / name).read_bytes(), before)
        self.assertEqual(p.replace('中' * 42), 'applied')
        with self.assertRaises(TeamtypeError) as e:
            p.replace('中' * 43)
        self.assertEqual(e.exception.code, 'invalid_operation_id')

    def test_script_ignored_path(self):
        p = self.p
        (p.root / '.teamtypeignore').write_text('probe.txt\n')
        p.start()
        with self.assertRaises(TeamtypeError):
            p.replace('ignored')
        self.assertEqual(p.path.read_text(), 'anchor\n')

    def test_script_workspace_boundaries(self):
        p = self.p
        outside = self.tmp / 'out'
        outside.write_text('outside')
        (p.root / 'linked').symlink_to(outside)
        (p.root / 'folder').symlink_to(self.tmp, target_is_directory=True)
        for name in ['../out', str(outside), '.teamtype/key', 'linked', 'folder/out', '.git/config']:
            with self.subTest(name=name), self.assertRaises(TeamtypeError):
                read_file(name, root=p.root)

    def test_binary_open_as_text(self):
        p = self.p
        before = b'\xff\xfe\x00binary'
        p.path.write_bytes(before)
        p.start()
        # Some editors decode a non-text file with replacement characters before open.
        with socket.socket(socket.AF_UNIX) as client:
            client.connect(str(p.socket))
            client.settimeout(4)
            request = {
                'jsonrpc': '2.0',
                'method': 'open',
                'id': 1,
                'params': {'uri': p.path.as_uri(), 'content': before.decode('utf8', 'replace')},
            }
            client.sendall(json.dumps(request).encode() + b'\n')
            self.assertTrue(client.recv(4096))
        self.assertEqual(p.path.read_bytes(), before)

    def test_offline_move_delete_and_real_edits(self):
        p = self.p
        for name in ['old', 'deleted', 'document']:
            (p.root / name).write_bytes(b'original')
        p.start()
        key = (p.state / 'key').read_bytes()
        p.stop()
        (p.root / 'new').mkdir()
        (p.root / 'old').rename(p.root / 'new/改名 #1')
        (p.root / 'deleted').unlink()
        (p.root / 'document').write_text('offline\n')
        (p.root / 'image').write_bytes(b'\xff\x00' * 1024)
        p.start()
        self.assertEqual((p.state / 'key').read_bytes(), key)
        self.assertEqual(self.submit('new/改名 #1', 'original', 'modified', 'rename'), 'applied')
        self.assertEqual(self.submit('document', 'offline', 'online', 'offline'), 'applied')
        p.stop(signal.SIGKILL)
        p.start()
        self.assertFalse((p.root / 'deleted').exists())
        self.assertFalse((p.root / 'old').exists())
        self.assertEqual((p.root / 'new/改名 #1').read_text(), 'modified')
        self.assertEqual((p.root / 'document').read_text(), 'online\n')
        self.assertEqual((p.root / 'image').read_bytes(), b'\xff\x00' * 1024)

    def test_large_mixed_tree(self):
        p = self.p
        binary = bytes(range(256)) * 32768
        (p.root / 'blob').write_bytes(binary)
        for i in range(240):
            child = p.root / f'dir{i % 8}/level2/{i}.txt'
            child.parent.mkdir(parents=True, exist_ok=True)
            child.write_text(f'leaf {i}')
        p.start()
        self.assertEqual(self.submit('dir7/level2/239.txt', '239', 'last', 'leaf'), 'applied')
        p.stop(signal.SIGKILL)
        p.start()
        self.assertEqual((p.root / 'dir7/level2/239.txt').read_text(), 'leaf last')
        self.assertEqual((p.root / 'blob').read_bytes(), binary)
        self.assertEqual(len(list(p.root.glob('dir*/level2/*.txt'))), 240)

    def test_external_save_during_empty_handshake(self):
        p = self.p
        p.start()
        updates = []

        def receive(message):
            if message['method'] == 'saveEmpty':
                p.path.write_text('anchor\nOFFLINE\n')
            if message['method'] == 'edit':
                updates.append(message['params'])

        with p.rpc() as call:
            req = edit('anchor\n', 0, 7, '', 'empty') | {'saveEmpty': True}
            self.assertEqual(call('edit', on_notification=receive, **req)['result'], 'success')
            call('cursor', ranges=[], on_notification=receive)
            self.assertEqual(p.path.read_text(), 'OFFLINE\n')
            self.assertEqual([u['delta'][0]['replacement'] for u in updates], ['OFFLINE\n'])
            after = edit('OFFLINE\n', 7, 7, '!', 'after-clear', revision=1)
            self.assertEqual(call('edit', **after)['result'], 'success')
        p.stop(signal.SIGKILL)
        p.start()
        self.assertEqual(p.path.read_text(), 'OFFLINE!\n')
        with p.rpc() as call:
            self.assertEqual(call('edit', **req).get('result'), 'already_applied')
            self.assertEqual(call('edit', **after).get('result'), 'already_applied')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary', type=Path, required=True)
    parser.add_argument('--steps', type=int, default=125)
    parser.add_argument('--seed', type=int, default=87377)
    args, rest = parser.parse_known_args()
    args.binary = args.binary.resolve(strict=True)
    os.umask(0o077)
    unittest.main(argv=['content-tests', *rest], verbosity=2)
