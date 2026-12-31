"""Exercise the real Bash launcher with a capturing Proton substitute.

These tests verify argument delivery to the panel helper, not CEF behavior
inside Wallpaper Engine. The latter requires the user's real Proton runtime.
"""
from pathlib import Path
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]


class LaunchCompatibilityTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix='we-launch-compat-')
        self.addCleanup(self.temporary.cleanup)
        self.base = Path(self.temporary.name)
        self.game = self.base / 'game with spaces'
        self.panel = self.game / 'package with spaces'
        (self.panel / 'video').mkdir(parents=True)
        (self.panel / 'gui').mkdir()
        (self.game / 'bin').mkdir()
        shutil.copyfile(ROOT / 'launch.sh', self.panel / 'launch.sh')
        for relative in ('panelhost.exe', 'video/we_video_engine.dll', 'gui/probe.exe'):
            (self.panel / relative).write_bytes(b'test fixture')
        for relative in ('launcher.exe', 'wallpaper64.exe'):
            (self.game / relative).write_bytes(b'test fixture')
        self.managed = {}
        for relative in ('mfmediaengine.dll', 'bin/mfmediaengine.dll',
                         'bin/mfreadwrite.dll', 'bin/we_mfbase.dll',
                         'bin/userenv.dll', 'bin/we_userenv_orig.dll'):
            data = ('test fixture: ' + relative).encode()
            (self.game / relative).write_bytes(data)
            self.managed[relative] = hashlib.sha256(data).hexdigest()
        (self.game / 'bin/.we-video-v1.json').write_text(json.dumps(self.managed))
        self.capture = self.base / 'capture.json'
        self.proton = self.base / 'capturing proton.py'
        self.proton.write_text(
            'import json, os, sys\n'
            'from pathlib import Path\n'
            "Path(os.environ['CAPTURE']).write_text(json.dumps({\n"
            " 'args': sys.argv[1:],\n"
            " 'overrides': os.environ.get('WINEDLLOVERRIDES')}))\n"
            "sys.exit(int(os.environ.get('FAKE_EXIT', '0')))\n")
        self.runtime = ['runtime argument with spaces', 'waitforexitandrun']
        self.game_args = ['-run', 'wallpaper64.exe', '-nobrowse',
                          'literal "quotes" and spaces', 'literal $() `ticks` \\ end', '']

    def launch(self, flags=(), arguments=None, executable='launcher.exe', expected=0,
               exit_code=0):
        self.capture.unlink(missing_ok=True)
        if arguments is None:
            arguments = self.game_args
        env = dict(os.environ, SteamAppId='431960', CAPTURE=str(self.capture),
                   FAKE_EXIT=str(exit_code), WINEDLLOVERRIDES='unchanged.dll=n')
        result = subprocess.run(
            ['bash', self.panel / 'launch.sh', *flags, sys.executable, self.proton,
             *self.runtime, self.game / executable, *arguments],
            cwd=self.game, env=env, text=True, capture_output=True, timeout=10)
        self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
        self.log = (self.panel / 'launch.log').read_text()
        return json.loads(self.capture.read_text()) if self.capture.exists() else None

    def expected_panel(self, arguments, mode='--we-split-preview-original'):
        # CEF accessibility is enabled by default for automatic GUI events.
        accessibility = []
        if not mode.endswith('-direct') and not any(
                a.startswith('--force-renderer-accessibility') or a.startswith('--disable-renderer-accessibility')
                for a in arguments):
            accessibility = ['--force-renderer-accessibility']
        return [*self.runtime, str(self.panel / 'panelhost.exe'), mode, *arguments, *accessibility]

    def test_default_keeps_sandbox_and_preserves_every_other_argument(self):
        data = self.launch()
        self.assertEqual(data['args'], self.expected_panel(self.game_args))
        self.assertEqual(data['overrides'],
                         'unchanged.dll=n;we_video_engine=n;mfmediaengine=b;mfreadwrite=n,b;userenv=n,b')
        self.assertNotIn('--no-sandbox',str(data))
        self.assertIn('GUI accessibility requested: --force-renderer-accessibility', self.log)

    def test_auto_settings_optout_does_not_force_accessibility(self):
        data = self.launch(flags=['--no-auto-settings'])
        self.assertEqual(data['args'], [*self.runtime, str(self.panel / 'panelhost.exe'),
                        '--we-split-preview-original', *self.game_args])
        self.assertIn('GUI accessibility auto-request skipped', self.log)

    def test_existing_accessibility_flag_not_duplicated(self):
        arguments=[*self.game_args, '--force-renderer-accessibility']
        data = self.launch(arguments=arguments)
        self.assertEqual(data['args'],self.expected_panel(arguments))
        self.assertIn('existing --force-renderer-accessibility preserved', self.log)

    def test_disable_accessibility_warns_and_is_not_overridden(self):
        arguments=[*self.game_args, '--disable-renderer-accessibility']
        data = self.launch(arguments=arguments)
        self.assertEqual(data['args'],self.expected_panel(arguments))
        self.assertIn('WARNING: GUI accessibility disabled', self.log)

    def test_unsafe_arguments_rejected(self):
        for arg in ['--no-sandbox','--no-sandbox=0','--NO-SANDBOX','--disable-gpu-sandbox','--disable-web-security','--gui-compat']:
            self.assertIsNone(self.launch(arguments=[arg],expected=2))
            self.assertIsNone(self.launch(flags=[arg],expected=2))

    def test_direct(self):
        self.assertEqual(self.launch(flags=['--direct'])['args'],self.expected_panel(self.game_args,'--we-split-preview-direct'))

    def test_empty(self):
        self.assertEqual(self.launch(arguments=[])['args'],self.expected_panel([]))

    def test_cleanup_path_receives_no_gui_switch_even_with_direct_compatibility(self):
        data = self.launch(flags=['--direct', '--cleanup-com'])
        self.assertEqual(data['args'], [*self.runtime, str(self.panel / 'panelhost.exe'), '--we-clean-com'])
        self.assertNotIn('GUI compatibility requested:', self.log)

    def test_probe_path_receives_no_gui_switch_even_with_direct_compatibility(self):
        data = self.launch(flags=['--direct', '--probe-gui'])
        path = 'Z:' + str(self.game / 'bin/userenv.dll').replace('/', '\\')
        self.assertEqual(data['args'], [*self.runtime, str(self.panel / 'gui/probe.exe'), path])
        self.assertIn('GUI probe only', self.log)
        self.assertNotIn('GUI compatibility requested:', self.log)

    def test_non_game_passthrough_is_unchanged(self):
        arguments = ['existing argument']
        data = self.launch(flags=[], executable='unknown.exe', arguments=arguments)
        self.assertEqual(data['args'], [*self.runtime, str(self.game / 'unknown.exe'), *arguments])
        self.assertIn('Passing through the Steam command', self.log)
        self.assertNotIn('GUI compatibility requested:', self.log)

    def test_child_exit_status_is_preserved(self):
        data = self.launch(expected=37, exit_code=37)
        self.assertEqual(data['args'], self.expected_panel(self.game_args))


if __name__ == '__main__':
    unittest.main()
