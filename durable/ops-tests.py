"""Exercise deployment behavior with disposable shares. No installed unit is touched."""

import argparse
import contextlib
import hashlib
import io
import os
import platform
import runpy
import signal
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from verify import Peer, repo, wait_for


def load(name):
    return runpy.run_path(str(repo / 'deploy' / name))['main'].__globals__


class Scratch(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory(prefix='tt-ops-')
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.user = SimpleNamespace(pw_uid=os.getuid(), pw_dir=scratch.name)
        self.state = self.root / '.local/state/teamtype'
        self.state.mkdir(parents=True)
        (self.state / 'admin.lock').touch()
        self.share = self.root / 'teamtype_share'
        self.share.mkdir()


class Projects(Scratch):
    def setUp(self):
        super().setUp()
        self.admin = load('teamtype-admin')
        self.processes, self.enabled = {}, set()
        self.addCleanup(self.shutdown)
        self.admin.update(
            SHARE=self.share,
            STATE=self.state,
            unit=self.unit,
            IGNORE_TEMPLATE=repo / 'templates/.teamtypeignore',
            PRUNE_TEMPLATE=repo / 'templates/tt-prune.sh',
        )
        self.output = io.StringIO()
        capture = contextlib.redirect_stdout(self.output)
        capture.__enter__()
        self.addCleanup(capture.__exit__, None, None, None)

    def shutdown(self):
        for name in list(self.processes):
            self.unit('stop', name)

    def unit(self, action, name, *options, capture=False):
        # Emulate systemctl's enable state but run real ephemeral daemon processes.
        if action == 'show':
            active = 'active' if name in self.processes else 'inactive'
            enabled = 'enabled' if name in self.enabled else 'disabled'
            value = active if '--value' in options else f'ActiveState={active}\nUnitFileState={enabled}'
            return SimpleNamespace(stdout=value)
        if action == 'is-active':
            self.assertIsNone(self.processes[name].poll())
            return
        if action == 'enable':
            self.enabled.add(name)
            if '--now' not in options:
                return
            action = 'start'
        if action == 'disable':
            self.enabled.discard(name)
            if '--now' not in options:
                return
            action = 'stop'
        if action in ('stop', 'restart') and name in self.processes:
            p = self.processes.pop(name)
            p.send_signal(signal.SIGINT)
            try:
                self.assertEqual(p.wait(8), 0)
            finally:
                if p.poll() is None:
                    p.kill()
                    p.wait()
        if action in ('start', 'restart') and name not in self.processes:
            project = self.share / name
            (project / '.teamtype').mkdir(mode=0o700, exist_ok=True)
            (project / '.teamtype/socket').unlink(missing_ok=True)  # ExecStartPre
            with (self.state / f'{name}.log').open('wb') as log:
                self.processes[name] = subprocess.Popen(
                    [args.binary, 'share', '--no-join-code', '--show-secret-address', '--username', 'test'],
                    cwd=project,
                    stdin=subprocess.DEVNULL,
                    stdout=log,
                    stderr=subprocess.STDOUT,
                )
            wait_for(
                lambda: (project / '.teamtype/key').exists() and (project / '.teamtype/socket').is_socket(),
                'startup',
            )

    def test_create_restart_rename_reset_and_trash(self):
        a = self.admin
        a['create']('one')
        first = a['code']('one')
        old = self.share / 'one'
        self.assertEqual((old / '.teamtypeignore').read_bytes(), a['IGNORE_TEMPLATE'].read_bytes())
        self.assertTrue(os.access(old / 'tt-prune.sh', os.X_OK))
        (old / 'paper').write_text('keep this')
        a['create']('one')
        a['restart'](None)
        self.assertTrue(a['code']('one') == first)
        a['rename']('one', 'two')
        self.assertEqual(list(a['project_names']()), ['two'])
        self.assertTrue(a['code']('two') == first)
        a['reset_code']('two')
        self.assertTrue(a['code']('two') != first)
        self.assertEqual((self.share / 'two/paper').read_text(), 'keep this')
        a['delete']('two')
        self.assertEqual(list(a['project_names']()), [])
        self.assertEqual(next((self.share / '.trash').glob('*/two/paper')).read_text(), 'keep this')
        self.assertFalse(self.processes or self.enabled)

    def test_failed_rename_and_reset_restore_identity(self):
        a = self.admin
        a['create']('old')
        first = a['code']('old')
        for operation, params in [('rename', ('old', 'new')), ('reset_code', ('old',))]:

            def fail_once(action, *rest, **kw):
                if action == 'start':
                    a['unit'] = self.unit
                    raise OSError('simulated service start failure')
                return self.unit(action, *rest, **kw)

            a['unit'] = fail_once
            with self.assertRaises(OSError):
                a[operation](*params)
            self.assertTrue(a['code']('old') == first)
            self.assertEqual(list(a['project_names']()), ['old'])
            self.assertEqual(self.enabled, {'old'})

    def test_reset_after_crash_keeps_pending_edits_and_receipts(self):
        peer = Peer(self.share, args.binary, 'share')
        self.addCleanup(peer.close)
        peer.path.write_text('anchor\n')
        peer.start()
        old_code = peer.address()
        with peer.rpc():
            self.assertEqual(peer.replace('before-reset'), 'applied')
            self.assertEqual(peer.path.read_text(), 'anchor\n')
            peer.stop(signal.SIGKILL)
        self.admin['reset_code']('share')
        self.assertNotEqual(self.admin['code']('share').encode(), b'peer=' + old_code)
        self.assertEqual(peer.path.read_text(), 'anchor!\n')
        self.assertEqual(peer.replace('before-reset'), 'already_applied')
        self.assertEqual(peer.path.read_text(), 'anchor!\n')

    def test_prune_excludes_hidden_and_nonempty(self):
        for path in ['a b/sub', 'content/sub', '.git/a', '.teamtype/b', '.local/cache']:
            (self.share / path).mkdir(parents=True)
        (self.share / 'content/sub/.gitkeep').touch()
        command = ['sh', repo / 'templates/tt-prune.sh']
        result = subprocess.check_output([*command, self.share], text=True)
        self.assertIn('./a b/sub', result)
        self.assertTrue((self.share / 'a b/sub').is_dir())
        subprocess.run([*command, '--delete', self.share], check=True)
        self.assertFalse((self.share / 'a b').exists())
        for path in ['content/sub/.gitkeep', '.git/a', '.teamtype/b', '.local/cache']:
            self.assertTrue((self.share / path).exists())


class Updates(Scratch):
    def setUp(self):
        super().setUp()
        self.u = load('teamtype-update-check')

    def test_beta_installer_recognizes_its_own_binary(self):
        # Exercise only the actual shell version gate, outside of root bootstrap.
        script = (repo / 'deploy/bootstrap').read_text()
        gate = script[script.index('version=$("$binary"') : script.index('if [[ $binary !=')]
        result = subprocess.run(['bash', '-euc', 'binary=$1\n' + gate, 'bootstrap', args.binary], check=False)
        self.assertEqual(result.returncode, 0, 'bootstrap rejected the released binary')

    def test_channel_order(self):
        releases = [
            {'tag_name': t, 'prerelease': '_' in t, 'draft': False}
            for t in ('v0.1.3_canary', 'v0.1.2_beta', 'v0.1.1', 'v0.1.10_beta', 'v0.1.10')
        ]
        releases.append({'tag_name': 'v5.0.1', 'prerelease': False, 'draft': True})
        for end, expected in [(3, 'v0.1.2_beta'), (4, 'v0.1.10_beta'), (6, 'v0.1.10')]:
            self.assertEqual(self.u['latest_linux'](releases[:end])['tag_name'], expected)
        current = [{'tag_name': t, 'prerelease': True, 'draft': False}
                   for t in ('v0.1.5_alpha', 'v0.1.4_beta', 'v0.1.3_canary')]
        self.assertEqual(self.u['latest_linux'](current)['tag_name'], 'v0.1.4_beta')

    def test_migration_from_official(self):
        old = self.u['version_number']('0.9.3')
        new = self.u['version_number']('v0.1.2_beta')
        self.assertTrue(self.u['needs_update'](old, new))
        self.assertFalse(self.u['needs_update'](old, self.u['version_number']('0.1.1')))
        self.assertFalse(self.u['needs_update'](new, new))
        self.assertFalse(self.u['needs_update'](self.u['version_number']('0.1.2'), new))
        self.assertFalse(self.u['needs_update'](self.u['version_number']('0.1.10_beta'), new))

    def test_update_rollback(self):
        u = self.u
        u['TEAMTYPE'] = self.root / 'teamtype'
        u['TEAMTYPE'].write_bytes(b'previous')
        candidate = self.root / 'candidate'
        candidate.write_bytes(b'new')
        u['binary_version'] = lambda *_: (0, 1, 1, True)
        attempts = []

        def run(cmd, **kwargs):
            if 'list-units' in cmd:
                return 'teamtype-share@one.service loaded active running\nteamtype-share@two.service loaded active running'
            if 'show' in cmd:
                return 'path=' + str(u['TEAMTYPE']) + ' '
            if 'restart' in cmd:
                current = u['TEAMTYPE'].read_bytes()
                attempts.append((cmd[-1], current))
                if 'two.service' in cmd[-1] and current == b'new':
                    raise RuntimeError('simulated failed restart')
            if 'is-active' in cmd:
                return 'active'
            return ''

        for name in ('one', 'two'):
            (self.state / (name + '.log')).write_text('0' * 64 + '#' + '1' * 64)
        u['run'] = run
        with self.assertRaisesRegex(RuntimeError, 'rolled back'):
            u['install_binary'](candidate, self.root, self.user, [], (0, 1, 2, False))
        self.assertEqual(u['TEAMTYPE'].read_bytes(), b'previous')
        self.assertEqual([v for _, v in attempts], [b'new', b'new', b'previous', b'previous'])

    def test_changed_download_rejected(self):
        name = 'teamtype-' + platform.machine() + '-unknown-linux-musl.tar.gz'
        item = {'name': name, 'digest': 'sha256:' + hashlib.sha256(b'original').hexdigest()}
        self.u['urlopen'] = lambda *_a, **_kw: io.BytesIO(b'cut short')
        with self.assertRaisesRegex(ValueError, 'SHA-256 mismatch'):
            self.u['download_binary']({'tag_name': 'v0.1.2_beta', 'assets': [item]}, self.root)
        self.assertFalse((self.root / 'teamtype').exists())


class Guard(Scratch):
    def setUp(self):
        super().setUp()
        self.g = load('teamtype-memory-guard')

    def test_thresholds_and_restart(self):
        g = self.g
        for avail, psi, rss, blocked in [
            (1, None, 0, False),
            (4096, 99, 0, False),
            (4096, 0, g['MAX_PROCESS_MB'], False),
            (4096, 0, 1, True),
        ]:
            reasons = g['memory_trigger'](avail, psi, rss, blocked)
            self.assertTrue(reasons)
            self.assertFalse(
                g['can_restart'](
                    {'reasons': reasons, 'blocked': blocked, 'available_mb': avail, 'psi_percent': psi}
                )
            )
        self.assertTrue(
            g['can_restart']({'reasons': [], 'blocked': False, 'available_mb': 4096, 'psi_percent': 0})
        )
        self.assertLessEqual(g['restart_delay'](10), 600)

    def test_client_alone_does_not_count_as_share(self):
        process = {'pid': 1, 'uid': os.getuid(), 'cwd': str(self.share / 'one'), 'cmdline': 'teamtype client'}
        self.g['teamtype_processes'] = lambda: [process]
        self.assertFalse(self.g['service_running'](self.user, 'teamtype-share@one.service'))
        process['cmdline'] = '/usr/local/bin/teamtype share --no-join-code --show-secret-address'
        self.assertTrue(self.g['service_running'](self.user, 'teamtype-share@one.service'))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary', required=True, type=Path)
    args = parser.parse_args()
    args.binary = args.binary.resolve(strict=True)
    os.umask(0o077)
    unittest.main(argv=['ops-tests'], verbosity=2)
