#!/usr/bin/env python3
"""Create allowlisted Linux runtime archives from the fork's verified binaries."""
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
for arch in ('x86_64', 'aarch64'):
    archive = source / f'teamtype-{arch}-unknown-linux-musl.tar.gz'
    checksum = hashlib.sha256(archive.read_bytes()).hexdigest()
    if checksum not in (root / 'deploy/install-teamtype').read_text():
        raise ValueError('Archive not pinned in the installer')
    with tarfile.open(archive) as original:
        files = {name: original.extractfile(name).read() for name in ('teamtype', 'AGPL-3.0-or-later.txt')}
    files['AGENTS.md'] = (root / 'release/AGENTS.md').read_bytes()
    files['templates/.teamtypeignore'] = (root / 'templates/.teamtypeignore').read_bytes()
    files['SHA256SUMS'] = ''.join(f'{hashlib.sha256(data).hexdigest()}  {name}\n'
                                  for name, data in files.items()).encode()
    target = output / f'teamtype-wrapper-v0.1.2_beta-linux-{arch}.tar.gz'
    with target.open('wb') as fd, gzip.GzipFile(filename='', fileobj=fd, mode='wb', mtime=0) as gz:
        with tarfile.open(fileobj=gz, mode='w') as package:
            for name, data in files.items():
                entry = tarfile.TarInfo('teamtype-wrapper/' + name)
                entry.size = len(data)
                entry.mode = 0o755 if name == 'teamtype' else 0o644
                package.addfile(entry, io.BytesIO(data))
    digests.append(f'{hashlib.sha256(target.read_bytes()).hexdigest()}  {target.name}\n')
(output / 'SHA256SUMS').write_text(''.join(digests))
