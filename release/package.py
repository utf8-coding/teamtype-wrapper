#!/usr/bin/env python3
"""Create runtime archives from the fork's verified binaries."""
import gzip
import hashlib
import io
import sys
import tarfile
from pathlib import Path

root = Path(__file__).resolve().parents[1]
source, output = map(Path, sys.argv[1:])
output.mkdir(parents=True, exist_ok=True)
digests = []
windows = (source / 'teamtype-x86_64-pc-windows-gnu.tar.gz').is_file()
for arch in (('x86_64',) if windows else ('x86_64', 'aarch64')):
    archive = source / ('teamtype-x86_64-pc-windows-gnu.tar.gz' if windows else
                        f'teamtype-{arch}-unknown-linux-musl.tar.gz')
    checksum = hashlib.sha256(archive.read_bytes()).hexdigest()
    if windows:
        if f'{checksum}  {archive.name}' not in (source / 'SHA256SUMS').read_text().splitlines():
            raise ValueError('Windows release checksum mismatch')
        members = ('teamtype.exe', 'AGPL-3.0-or-later.txt', 'iroh-quinn-udp-MIT.txt')
        guide = 'WINDOWS.md'
        target = output / 'teamtype-wrapper-v0.1.3_canary-windows-x86_64.tar.gz'
    else:
        if checksum not in (root / 'deploy/install-teamtype').read_text():
            raise ValueError('Archive not pinned in the installer')
        members = ('teamtype', 'AGPL-3.0-or-later.txt')
        guide = 'AGENTS.md'
        target = output / f'teamtype-wrapper-v0.1.2_beta-linux-{arch}.tar.gz'
    with tarfile.open(archive) as original:
        files = {name: original.extractfile(name).read() for name in members}
    files['AGENTS.md'] = (root / 'release' / guide).read_bytes()
    files['templates/.teamtypeignore'] = (root / 'templates/.teamtypeignore').read_bytes()
    files['SHA256SUMS'] = ''.join(f'{hashlib.sha256(data).hexdigest()}  {name}\n'
                                  for name, data in files.items()).encode()
    with target.open('wb') as fd, gzip.GzipFile(filename='', fileobj=fd, mode='wb', mtime=0) as gz:
        with tarfile.open(fileobj=gz, mode='w') as package:
            for name, data in files.items():
                entry = tarfile.TarInfo('teamtype-wrapper/' + name)
                entry.size = len(data)
                entry.mode = 0o755 if name == members[0] else 0o644
                package.addfile(entry, io.BytesIO(data))
    digests.append(f'{hashlib.sha256(target.read_bytes()).hexdigest()}  {target.name}\n')
(output / 'SHA256SUMS').write_text(''.join(digests))
