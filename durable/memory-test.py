"""Compare Linux startup high-water marks on byte-identical Teamtype histories."""
import argparse
import hashlib
import json
import os
import random
import signal
import string
import subprocess
import tempfile
import time
from pathlib import Path

from verify import Peer, edit_file, repo, wait_for


def make_tail(peer, count, kib):
    rng = random.Random(32)

    def text():
        return ''.join(rng.choices(string.ascii_letters, k=kib * 1024))

    current = text()
    peer.path.write_text(current + '\n')
    peer.start()
    # Check that the requested sample really contains the whole incremental tail.
    previous = peer.history.read_bytes()
    for n in range(count):
        replacement = text()
        result = edit_file('probe.txt', current, replacement, root=peer.root,
                           teamtype=str(peer.exe), operation_id=f'memory-{n}', timeout=30)
        assert result['status'] == 'applied'
        current = replacement
        data = peer.history.read_bytes()
        if not data.startswith(previous):
            raise RuntimeError('snapshot during generation; use the pre-compaction build as --writer')
        previous = data
    peer.stop(signal.SIGKILL)
    assert peer.path.read_text() == current + '\n'
    return previous


def measure(peer, exe, data):
    peer.history.write_bytes(data)
    peer.exe = exe
    expected = peer.path.read_bytes()
    start = time.monotonic()
    peer.start()
    ready = time.monotonic() - start
    status = Path(f'/proc/{peer.proc.pid}/status').read_text().splitlines()
    sample = {key: round(int(line.split()[1]) / 1024, 1) for line in status
              if (key := line.split(':')[0]) in {'VmRSS', 'VmHWM'}}
    peer.stop()
    assert expected == peer.path.read_bytes()
    assert b'Detected change' not in peer.log.read_bytes()
    return dict(sample, seconds=round(ready, 2)), peer.history.read_bytes()


def checkpoint(peer, binary):
    peer.exe = binary
    peer.path.write_bytes(b'anchor\n')
    peer.start()
    before = peer.history.stat().st_ino
    # More than one MiB of increments, with no shutdown or reconnect.
    for i in range(17):
        assert peer.replace('bulk-' + str(i), 'anchor' + 'x' * 65536) == 'applied'
    wait_for(lambda: peer.history.stat().st_ino != before, 'live checkpoint', timeout=30)
    expected = peer.path.read_bytes()
    assert len(expected) == 17 * 65536 + 7
    peer.stop(signal.SIGKILL)
    peer.start()
    assert peer.replace('bulk-16', 'anchor' + 'x' * 65536) == 'already_applied'
    assert peer.path.read_bytes() == expected
    peer.stop()
    print('PASS live snapshot, immediate SIGKILL, exact text and durable receipt')


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument('--binary', type=Path, default=repo / 'bin/durable/teamtype')
    args.add_argument('--baseline', type=Path)
    args.add_argument('--writer', type=Path)
    args.add_argument('--changes', type=int, default=12)
    args.add_argument('--kib', type=int, default=32)
    args.add_argument('--checkpoint', action='store_true')
    options = args.parse_args()
    binary = options.binary.resolve()
    baseline = options.baseline.resolve() if options.baseline else None
    writer = options.writer.resolve() if options.writer else baseline or binary
    os.umask(0o077)
    with tempfile.TemporaryDirectory(prefix='tt-mem-') as tmp:
        peer = Peer(Path(tmp), writer, 'share')
        try:
            if options.checkpoint:
                checkpoint(peer, binary)
                return
            data = make_tail(peer, options.changes, options.kib)
            print('input', len(data), 'bytes', hashlib.sha256(data).hexdigest())
            if baseline:
                old, reference = measure(peer, baseline, data)
                print('baseline', json.dumps(old), flush=True)
            new, snapshot = measure(peer, binary, data)
            print('candidate', json.dumps(new), flush=True)
            if baseline:
                if reference != snapshot:
                    # Snapshot encoding can vary across versions. Compare causal heads instead.
                    before = Path(tmp) / 'reference.am'
                    before.write_bytes(reference)
                    subprocess.run(['node', '-e', '''
                        const A = require('@automerge/automerge');
                        const fs = require('node:fs');
                        const heads = process.argv.slice(1).map(p => A.getHeads(A.load(fs.readFileSync(p))).sort());
                        require('node:assert/strict').deepEqual(heads[0], heads[1]);
                    ''', before, peer.history], check=True)
                print('PASS same history and content')
            compact, _ = measure(peer, binary, snapshot)
            print('candidate after checkpoint', json.dumps(compact))
        finally:
            peer.close()


if __name__ == '__main__':
    main()
