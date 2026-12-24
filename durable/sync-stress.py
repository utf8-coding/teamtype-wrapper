"""Disposable file-watcher and editor protocol probes. No project directory is accepted."""

import argparse
import hashlib
import json
import os
import signal
import socket
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path

from verify import Peer, TeamtypeError, wait_for


@contextmanager
def rpc(peer):
    with socket.socket(socket.AF_UNIX) as client:
        client.settimeout(5)
        client.connect(str(peer.socket))
        with client.makefile('rb') as stream:

            def call(method, **params):
                request = {
                    'jsonrpc': '2.0',
                    'id': 1,
                    'method': method,
                    'params': dict(uri=peer.path.as_uri(), **params),
                }
                client.sendall(json.dumps(request).encode() + b'\n')
                while line := stream.readline():
                    response = json.loads(line)
                    if response.get('id') == 1:
                        return response
                raise ConnectionError('RPC closed')

            yield call


def check(condition, label):
    if not condition:
        raise AssertionError(label)


def assert_success(response):
    check(response.get('result') == 'success', str(response))


def insert(at, text):
    point = {'line': 0, 'character': at}
    return [{'range': {'start': point, 'end': point}, 'replacement': text}]


def local(root, binary, case):
    peer = Peer(root, binary, 'share')
    peer.path.write_text('anchor\n')
    try:
        peer.start()
        with rpc(peer) as call:
            if case == 'unobserved-save-before-open':
                peer.path.write_text('anchor-DISK\n')
            assert_success(call('open', content=peer.path.read_text()))
            if case == 'external-save-during-open':
                peer.path.write_text('anchor-DISK\n')
                time.sleep(0.45)  # cover both watcher and rescan debounce periods
            if case == 'delete-during-open':
                peer.path.unlink()
                time.sleep(0.45)
            if case in ('rejected-retry', 'same-text-independent', 'disk-reload', 'legacy-reload'):
                before = peer.path.read_bytes()
                digest = hashlib.sha256(before).hexdigest()
                payload = {
                    'revision': 0,
                    'delta': insert(6, '!'),
                    'operationId': 'intent-1',
                    'baseHash': digest,
                }
                if case == 'rejected-retry':
                    for invalid in [{'revision': 8}, {'baseHash': 'bad'}, {'delta': insert(500, '!')}]:
                        check('error' in call('edit', **(payload | invalid)), 'invalid edit accepted')
                    assert_success(call('edit', **payload))
                    check(call('edit', **payload).get('result') == 'already_applied', 'lost receipt')
                else:
                    check(peer.replace('remote') == 'applied', 'concurrent writer failed')
                    if case == 'legacy-reload':
                        assert_success(call('edit', revision=0, delta=insert(6, '!')))
                    else:
                        assert_success(call('edit', **payload, diskReload=case == 'disk-reload'))
            assert_success(call('close'))
        if case == 'delete-during-open':
            check(not peer.path.exists(), 'deleted file recreated on close')
        else:
            expected = (
                'anchor-DISK\n'
                if case in ('unobserved-save-before-open', 'external-save-during-open')
                else 'anchor!!\n'
                if case in ('same-text-independent', 'legacy-reload')
                else 'anchor!\n'
            )
            check(peer.path.read_text() == expected, f'expected {expected!r}, got {peer.path.read_text()!r}')
        peer.stop()
    finally:
        peer.close()


def script_race(root, binary, rounds):
    peer = Peer(root, binary, 'share')
    peer.path.write_text('anchor\n')
    try:
        peer.start()
        with ThreadPoolExecutor(8) as pool:
            for i in range(rounds):
                keys = [f'{i}-{j}' for j in range(4)]

                def change(key):
                    return peer.replace(key, f'anchor[{key}]')

                results = list(pool.map(change, keys + keys[::-1]))
                check(
                    results.count('applied') == 4 and results.count('already_applied') == 4,
                    f'unexpected results at {i}: {results}',
                )
        peer.stop(signal.SIGKILL)
        peer.start()
        text = peer.path.read_text()
        for i in range(rounds):
            for j in range(4):
                key = f'{i}-{j}'
                check(text.count(f'[{key}]') == 1, f'missing or repeated {key}')
                check(peer.replace(key, f'anchor[{key}]') == 'already_applied', 'retry after SIGKILL')
        check(text == peer.path.read_text(), 'changed on retry')
        peer.stop()
    finally:
        peer.close()


def same_files(peers, values):
    try:
        return all((p.root / name).read_bytes() == data for p in peers for name, data in values.items())
    except FileNotFoundError:
        return False


def network(root, binary, guest_binary, rounds):
    # Keep all three processes alive while rotating the sole writer, then edit concurrently.
    host = Peer(root, binary, 'share')
    guests = [Peer(root / str(i), guest_binary, 'join') for i in range(2)]
    peers = [host, *guests]
    names = ['sub/正文 #1.tex', 'main.tex', 'mybibfile.bib']
    values = {name: b'anchor\n' for name in names}
    (host.root / 'sub').mkdir()
    (host.root / '.teamtypeignore').write_text('private/\n')
    (host.root / 'private').mkdir()
    (host.root / 'private' / 'ignored').write_text('local')
    for name, data in values.items():
        (host.root / name).write_bytes(data)
    try:
        host.start()
        for g in guests:
            (g.state / 'config').write_bytes(b'peer=' + host.address() + b'\n')
        if guest_binary != binary:
            host.wait_published()
        for g in guests:
            g.start()
        for g in guests:
            g.wait_connected()
        wait_for(lambda: same_files(peers, values), 'initial sync', timeout=35)
        check(not any((g.root / 'private/ignored').exists() for g in guests), 'ignore rule failed')
        for i in range(rounds):
            writer = peers[i % 3]
            for name, length in zip(names, (3111, 25, 291)):
                fragment = f'round-{i:04d}'.ljust(length - 1, 'x').encode() + b'\n'
                values[name] += fragment
                if i % 2:
                    swap = writer.root / 'pending~'
                    swap.write_bytes(values[name])
                    swap.replace(writer.root / name)
                else:
                    (writer.root / name).write_bytes(values[name])
            wait_for(lambda: same_files(peers, values), f'writer {i % 3} round {i}', timeout=12)
        time.sleep(0.65)
        check(same_files(peers, values), 'spontaneous extra edit')
        print(
            'PASS three peers: three files, atomic/ordinary writes, rotating sender, ignore rules', flush=True
        )
        for g in guests:
            g.proc.send_signal(signal.SIGSTOP)
        try:
            for g in guests:
                (g.root / 'main.tex').write_bytes(values['main.tex'] + b'identical intent\n')
        finally:
            for g in guests:
                g.proc.send_signal(signal.SIGCONT)
        values['main.tex'] += b'identical intent\n' * 2
        wait_for(lambda: same_files(peers, values), 'two independent same-text writes', timeout=14)
        time.sleep(0.6)
        check(same_files(peers, values), 'independent edits diverged')
        print('PASS independent same-text writes preserved twice', flush=True)
        for g in guests:
            g.stop(stock_cleanup=g.exe != binary)
        host.stop()
    finally:
        for p in peers:
            if p.proc and p.proc.poll() is None:
                p.proc.send_signal(signal.SIGCONT)
            p.close()


def offline(root, binary):
    a, b = (Peer(root, binary, role) for role in ['share', 'join'])
    blob = bytes(range(256)) * 16384
    a.path.write_text('a\nanchor\nz\n')
    (a.root / 'have space.bin').write_bytes(blob)
    (a.root / 'empty').touch()
    (a.root / 'nested').mkdir()
    (a.root / 'nested/old').write_text('old')
    try:
        a.start()
        (b.state / 'config').write_bytes(b'peer=' + a.address() + b'\n')
        time.sleep(8)
        b.start()
        expected = {
            'empty': b'',
            'nested/old': b'old',
            'probe.txt': a.path.read_bytes(),
            'have space.bin': blob,
        }
        wait_for(lambda: same_files([b], expected), 'initial mixed content', timeout=45)
        b.stop()
        a.path.write_text('a-updated\nanchor\nz\n')
        b.path.write_text('a\nanchor\nz-updated\n')
        (b.root / 'nested/old').rename(b.root / 'nested/new')
        (a.root / 'empty').unlink()
        time.sleep(0.6)
        b.start()
        merged = {'probe.txt': b'a-updated\nanchor\nz-updated\n', 'nested/new': b'old'}
        wait_for(
            lambda: (
                same_files([a, b], merged)
                and not (a.root / 'nested/old').exists()
                and not (b.root / 'empty').exists()
            ),
            'offline merge, delete and rename',
            timeout=32,
        )
        for sender, receiver, data in [(a, b, b'now-text'), (b, a, b'\xff\x00\x88')]:
            (sender.root / 'have space.bin').write_bytes(data)
            wait_for(
                lambda peer=receiver, expected=data: same_files([peer], {'have space.bin': expected}),
                'file type conversion',
                timeout=16,
            )
        b.stop()
        a.stop()
        print('PASS concurrent offline edits, delete, rename, empty file, 4 MiB binary, file type changes')
    finally:
        a.close()
        b.close()


def cached_reconnect(root, binary):
    host, guest = (Peer(root, binary, role) for role in ['share', 'join'])
    host.path.write_text('anchor\n')
    try:
        host.start()
        address = host.address()
        (guest.state / 'config').write_bytes(b'peer=' + address + b'\n')
        guest.start()
        guest.wait_connected()
        wait_for(lambda: same_files([guest], {'probe.txt': b'anchor\n'}), 'initial sync')
        guest.stop(signal.SIGKILL)
        host.stop(signal.SIGKILL)
        disabled = b'iroh_dns_domain=unreachable.invalid\niroh_pkarr_relay=http://127.0.0.1:1/pkarr\n'
        (host.state / 'config').write_bytes(disabled)
        (guest.state / 'config').write_bytes(b'peer=' + address + b'\n' + disabled)
        guest.start()
        check(guest.replace('offline') == 'applied', 'could not edit offline')
        host.start()
        check(host.address() == address, 'changed node identity')
        guest.wait_connected()
        wait_for(lambda: same_files([host, guest], {'probe.txt': b'anchor!\n'}), 'cached sync')
        check(guest.replace('offline') == 'already_applied', 'lost operation receipt')
        guest.stop()
        host.stop()
        print('PASS restart both peers without discovery, offline edit, identity and receipt')
    finally:
        host.close()
        guest.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary', type=Path, required=True)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--guests', type=Path, help='run network probes with these two join processes')
    mode.add_argument('--offline', action='store_true', help='disconnect, edit on both sides and reconnect')
    mode.add_argument('--cached-reconnect', action='store_true', help='restart with discovery unavailable')
    parser.add_argument('--rounds', type=int, default=12)
    args = parser.parse_args()
    os.umask(0o077)
    binary = args.binary.resolve()
    if args.guests or args.offline or args.cached_reconnect:
        with tempfile.TemporaryDirectory(prefix='tt-3peer-') as tmp:
            try:
                if args.cached_reconnect:
                    cached_reconnect(Path(tmp), binary)
                elif args.offline:
                    offline(Path(tmp), binary)
                else:
                    network(Path(tmp), binary, args.guests.resolve(), args.rounds)
            except Exception:
                for log in Path(tmp).rglob('*.log'):
                    print(
                        log.relative_to(tmp),
                        [
                            l[:128]
                            for l in log.read_text(errors='replace').splitlines()
                            if 'panicked' in l or 'error' in l.lower() or 'Failed to' in l
                        ][-4:],
                    )
                raise
        return
    failures = []
    for case in [
        'scripts',
        'rejected-retry',
        'same-text-independent',
        'disk-reload',
        'legacy-reload',
        'external-save-during-open',
        'unobserved-save-before-open',
        'delete-during-open',
    ]:
        with tempfile.TemporaryDirectory(prefix='tt-race-') as tmp:
            try:
                if case == 'scripts':
                    script_race(Path(tmp), binary, args.rounds)
                else:
                    local(Path(tmp), binary, case)
                print('PASS', case, flush=True)
            except (AssertionError, RuntimeError, OSError, TeamtypeError, ValueError) as error:
                print('FAIL', case, error, flush=True)
                failures.append(case)
    if failures:
        raise SystemExit(f'{len(failures)} failed: {failures}')


if __name__ == '__main__':
    main()
