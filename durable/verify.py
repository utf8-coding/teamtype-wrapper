"""Integration tests. Launch only disposable projects with fresh peer identities."""
import argparse
import hashlib
import json
import os
import re
import signal
import socket
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path

repo = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(repo / 'skill/teamtype-edit/scripts'))
from teamtype_wrapper import TeamtypeError, edit_file, read_file

__all__ = ['Peer', 'TeamtypeError', 'edit_file', 'read_file', 'repo', 'wait_for']


def wait_for(condition, name, timeout=12):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if condition():
            return
        time.sleep(.005)
    raise RuntimeError('timed out waiting for ' + name)


class Peer:
    def __init__(self, root, exe, role):
        self.root = root / role
        self.exe = exe
        self.role = role
        self.state = self.root / '.teamtype'
        self.state.mkdir(parents=True, mode=0o700)
        self.path = self.root / 'probe.txt'
        self.history = self.state / 'doc'
        self.socket = self.state / 'socket'
        self.log = root / (role + '.log')
        self.proc = None

    def start(self):
        assert not self.proc or self.proc.poll() is not None
        self.socket.unlink(missing_ok=True)
        flags = ['--no-join-code', '--show-secret-address'] if self.role == 'share' else []
        with self.log.open('wb') as log:
            self.proc = subprocess.Popen([self.exe, self.role, *flags, '--username', 'test'],
                                         cwd=self.root, stdin=subprocess.DEVNULL,
                                         stdout=log, stderr=subprocess.STDOUT)
        wait_for(lambda: self.socket.is_socket() or self.proc.poll() is not None, self.role)
        assert self.proc.poll() is None, 'peer failed at startup'
        if self.role == 'share':
            wait_for(self.address, 'disposable address')

    def address(self):
        match = re.search(rb'[a-f0-9]{64}#[a-f0-9]{64}', self.log.read_bytes())
        return match and match.group()

    def wait_published(self):
        if b'Checking share address via DNS.' not in self.log.read_bytes():
            time.sleep(5)  # Older hosts have no publication status.
            return
        wait_for(lambda: b'Share address confirmed via DNS.' in self.log.read_bytes()
                 or b'Share address unconfirmed via DNS.' in self.log.read_bytes(), 'DNS publication status', 18)
        if b'Share address unconfirmed via DNS.' in self.log.read_bytes():
            print('Host DNS publication unconfirmed before join', file=sys.stderr)

    def wait_connected(self):
        def connected():
            log = self.log.read_bytes()
            if self.proc.poll() is not None:
                reason = 'discovery failed' if b'discovery' in log.lower() else 'join exited'
                raise RuntimeError(f'{reason} before peer connection (exit {self.proc.returncode})')
            return b'Connected to peer:' in log
        wait_for(connected, 'join connection', 35)

    def stop(self, sig=signal.SIGINT, *, stock_cleanup=False):
        self.proc.send_signal(sig)
        status = self.proc.wait(5)
        tail = re.sub(rb'[0-9a-f]{32,}', b'<id>', self.log.read_bytes())[-1200:]
        if (stock_cleanup and status == 1 and b'Got SIGINT' in tail
                and b'watcher.rs:64:22' in tail and b'Unable to send over mpsc channel' in tail):
            print('Stock 0.9.3 watcher panic during fixture shutdown', file=sys.stderr)
            return
        assert status == (-9 if sig == signal.SIGKILL else 0), (self.role, status, tail)
        assert b'panicked' not in tail, tail

    def close(self):
        if self.proc and self.proc.poll() is None:
            self.proc.kill()
            self.proc.wait(5)

    def replace(self, key, new='anchor!'):
        return edit_file('probe.txt', 'anchor', new, root=self.root, teamtype=str(self.exe),
                         operation_id=key)['status']

    @contextmanager
    def rpc(self):
        with socket.socket(socket.AF_UNIX) as sock:
            sock.settimeout(4)
            sock.connect(str(self.socket))
            with sock.makefile('rb') as stream:
                def call(method, read=True, notification=None, on_notification=None, **params):
                    # Reuse the JSON-RPC ID deliberately. It is only a response correlation ID.
                    msg = {'jsonrpc': '2.0', 'id': 42, 'method': method,
                           'params': {'uri': self.path.as_uri(), **params}}
                    sock.sendall(json.dumps(msg).encode() + b'\n')
                    while read:
                        response = stream.readline()
                        if not response:
                            return None
                        result = json.loads(response)
                        if on_notification and 'method' in result:
                            on_notification(result)
                        if notification and result.get('method') == notification:
                            return result
                        if result.get('id') == 42:
                            return result
                assert call('open', content=self.path.read_text())['result'] == 'success'
                yield call


def local(root, binary):
    p = Peer(root, binary, 'share')
    p.path.write_text('anchor\n')
    try:
        p.start()
        key = p.address()
        second = subprocess.run([binary, 'share', '--no-join-code', '--username', 'second'],
                                cwd=p.root, stdin=subprocess.DEVNULL, capture_output=True, timeout=5, check=False)
        assert second.returncode and b'another Teamtype daemon' in second.stderr + second.stdout
        assert p.replace('request') == 'applied'
        p.stop(signal.SIGKILL)
        p.path.write_text('offline\nanchor!\n')
        p.start()
        assert key == p.address()
        p.path.write_text('offline\nanchor!-DISK\n')
        assert p.replace('request') == 'already_applied'
        assert p.path.read_text() == 'offline\nanchor!-DISK\n'
        try:
            p.replace('request', 'different')
        except TeamtypeError as e:
            assert 'reused' in str(e)
        else:
            raise AssertionError('accepted a different payload for an existing ID')
        with ThreadPoolExecutor(4) as pool:
            results = list(pool.map(p.replace, ['another'] * 4))
        assert results.count('applied') == 1 and results.count('already_applied') == 3
        assert p.path.read_text() == 'offline\nanchor!!-DISK\n'
        assert p.replace(None) == 'applied'
        assert p.replace('noop', 'anchor') == 'unchanged'
        print('PASS exclusive writer, SIGKILL, offline edit, parallel retries, legacy client')
        point = {'line': 0, 'character': 0}
        request = {
            'operationId': 'editor', 'baseHash': hashlib.sha256(p.path.read_bytes()).hexdigest(),
            'revision': 0, 'delta': [{'range': {'start': point, 'end': point}, 'replacement': '🙂'}],
        }
        with p.rpc() as call:
            for bad in [{'revision': 90}, {'baseHash': 'expired'}, {'delta': request['delta'] * 2}]:
                assert 'error' in call('edit', **(request | bad))
            # Drop the response to a valid request, then kill the process after projection.
            call('edit', read=False, **request)
            wait_for(lambda: p.path.read_text().startswith('🙂'), 'editor projection')
        p.stop(signal.SIGKILL)
        p.start()
        with p.rpc() as call:
            assert call('edit', **request)['result'] == 'already_applied'
            assert 'error' in call('edit', **(request | {'operationId': 'stale'}))
        assert p.path.read_text() == '🙂offline\nanchor!!!-DISK\n'
        print('PASS dropped response, bad revision, stale base, reused RPC number, Unicode')
        p.stop(signal.SIGTERM)
        p.start()
        before = p.path.read_bytes()
        with p.rpc() as call:
            # A directory at the journal destination causes rename to fail before publication.
            (p.state / 'pending-v1').mkdir()
            assert call('replaceOnce', operationId='io', old_text='anchor', new_text='lost') is None
        assert p.proc.wait(5) != 0
        assert p.path.read_bytes() == before
        (p.state / 'pending-v1').rmdir()
        p.start()
        assert p.replace('io', 'anchor?') == 'applied'
        assert p.path.read_bytes() == before.replace(b'anchor', b'anchor?')
        print('PASS storage failure before publish, restart, SIGTERM and SIGINT')
        clear = {
            'operationId': 'clear', 'saveEmpty': True, 'revision': 0,
            'baseHash': hashlib.sha256(p.path.read_bytes()).hexdigest(),
            'delta': [{'range': {'start': point, 'end': {'line': 2, 'character': 0}}, 'replacement': ''}],
        }
        with p.rpc() as call:
            assert call('edit', notification='saveEmpty', **clear)['method'] == 'saveEmpty'
            assert (p.state / 'pending-v1').is_file() and p.path.read_bytes()
            p.stop(signal.SIGKILL)
        p.start()
        assert not p.path.read_bytes() and not (p.state / 'pending-v1').exists()
        with p.rpc() as call:
            assert call('edit', **clear)['result'] == 'already_applied'
        p.stop()
        print('PASS interrupted saveEmpty handshake and receipt replay')
    finally:
        p.close()


def mixed(root, binary, stock, role, sig):
    host = Peer(root, binary if role == 'share' else stock, 'share')
    guest = Peer(root, stock if role == 'share' else binary, 'join')
    receiver, writer = (host, guest) if role == 'share' else (guest, host)
    initial = b'Start.\n'
    marker = b'The writer added this line once.\n'
    host.path.write_bytes(initial)
    (host.root / 'tick').write_bytes(b'0')
    (host.root / '.teamtypeignore').write_text('ignored.bin\n')
    (host.root / 'ignored.bin').write_bytes(b'\xffignored')
    try:
        host.start()
        address = host.address()
        (guest.state / 'config').write_bytes(b'peer=' + address + b'\n')
        if guest.exe != binary:
            host.wait_published()
        guest.start()
        guest.wait_connected()
        wait_for(lambda: guest.path.exists() and guest.path.read_bytes() == initial, 'initial sync', 30)
        assert not (guest.root / 'ignored.bin').exists()
        time.sleep(1.2)  # Stock 0.9.3 saves at most once per second.
        old = receiver.history.read_bytes()
        (writer.root / 'tick').write_bytes(b'1')
        wait_for(lambda: (receiver.root / 'tick').read_bytes() == b'1' and receiver.history.read_bytes() != old, 'warmup')
        with writer.path.open('ab') as f:
            f.write(marker)
        wait_for(lambda: receiver.path.read_bytes() == initial + marker, 'one write')
        receiver.stop(sig)
        time.sleep(1.3)
        if receiver is host:
            guest.stop(stock_cleanup=True)
        receiver.start()
        if receiver is host:
            assert host.address() == address
            if guest.exe != binary:
                host.wait_published()
            guest.start()
        guest.wait_connected()
        (writer.root / 'tick').write_bytes(b'2')
        wait_for(lambda: (receiver.root / 'tick').read_bytes() == b'2', 'resync', 60)
        blob = receiver.root / 'sub' / 'data.bin'
        other = writer.root / 'sub' / 'data.bin'
        blob.parent.mkdir()
        blob.write_bytes(b'\xff\xfe\x00')
        wait_for(lambda: other.exists() and other.read_bytes() == b'\xff\xfe\x00', 'binary')
        other.unlink()
        wait_for(lambda: not blob.exists(), 'delete')
        time.sleep(1.3)
        assert host.path.read_bytes() == guest.path.read_bytes() == initial + marker
        guest.stop(stock_cleanup=guest is writer)
        host.stop(stock_cleanup=host is writer)
        if os.environ.get('CHECK_AUTOMERGE'):
            subprocess.run(['node', repo / 'durable/check-history.cjs', writer.history, receiver.history], check=True)
        print('PASS mixed', role, sig.name, 'one write, resync, ignored file, nested binary, deletion')
    finally:
        host.close()
        guest.close()


def upgrade(root, binary, stock):
    p = Peer(root, stock, 'share')
    p.path.write_text('anchor\n')
    try:
        p.start()
        key = p.address()
        wait_for(lambda: p.history.exists() and p.history.stat().st_size > 0, 'legacy history')
        p.stop(stock_cleanup=True)
        p.path.write_text('offline\nanchor\n')
        p.exe = binary
        p.start()
        assert key == p.address()
        assert p.replace('upgrade') == 'applied'
        assert p.path.read_text() == 'offline\nanchor!\n'
        p.stop()
        assert not (p.state / 'pending-v1').exists()
        p.exe = stock
        p.start()
        assert key == p.address()
        assert p.path.read_text() == 'offline\nanchor!\n'
        assert b'Detected change' not in p.log.read_bytes()
        assert p.replace(None) == 'applied'
        assert p.path.read_text() == 'offline\nanchor!!\n'
        p.stop(stock_cleanup=True)
        print('PASS upgrade and rollback, same key, offline contents, legacy RPC')
    finally:
        p.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary', type=Path, default=repo / 'bin/durable/teamtype')
    parser.add_argument('--stock', default='teamtype')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--mixed', choices=['share', 'join'])
    mode.add_argument('--upgrade', action='store_true')
    parser.add_argument('--kill', action='store_true')
    args = parser.parse_args()
    os.umask(0o077)
    binary = args.binary.resolve()
    assert b'durable-v1' in subprocess.check_output([binary, '--version'])
    with tempfile.TemporaryDirectory(prefix='tt-test-') as tmp:
        if args.upgrade:
            upgrade(Path(tmp), binary, args.stock)
        elif args.mixed:
            mixed(Path(tmp), binary, args.stock, args.mixed, signal.SIGKILL if args.kill else signal.SIGINT)
        else:
            local(Path(tmp), binary)
