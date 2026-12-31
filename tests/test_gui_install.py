"""Managed GUI pair: unchanged runtime, exact manifests, rollback and launch."""
from pathlib import Path
import hashlib
import json
import os
import shutil
import subprocess as sp
import sys
import tempfile
import unittest
from unittest import mock

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import host
from gui.prepare import ALIAS,SYMBOL,read_exports


class GuiInstallTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.build=tempfile.TemporaryDirectory(prefix='we-gui-fixture-')
        folder=Path(cls.build.name)
        (folder/'source.s').write_text('.text\n.globl fake\nfake: ret\n')
        sp.run(['as','--64',folder/'source.s','-o',folder/'source.o'],check=True)
        cls.images=[]
        for native in (False,True):
            definition=('LIBRARY userenv.dll\nEXPORTS\n'
                        'CreateEnvironmentBlock=fake @1\n'
                        'DestroyEnvironmentBlock=fake @3\n'
                        'Forwarded=kernel32.GetLastError @5\n'
                        'OrdinalOnly=fake @138 NONAME\n')
            if native:definition+=SYMBOL+'=fake @9\n'
            (folder/'source.def').write_text(definition)
            sp.run(['ld','-mi386pep','--no-insert-timestamp','--dll','--entry','fake',
                    folder/'source.def',folder/'source.o','-o',folder/'userenv.dll'],check=True)
            cls.images.append((folder/'userenv.dll').read_bytes())

    @classmethod
    def tearDownClass(cls):
        cls.build.cleanup()

    def setUp(self):
        self.temporary=tempfile.TemporaryDirectory(prefix='we-gui-install-')
        self.base=Path(self.temporary.name)
        self.root=self.base/'game with spaces'
        self.bin=self.root/'bin'
        self.bin.mkdir(parents=True)
        self.prefix=self.base/'pfx'
        system=self.prefix/'drive_c/windows/system32'
        system.mkdir(parents=True)
        self.original=system/'mfreadwrite.dll'
        self.original.write_bytes(b'UNMODIFIED MF ORIGINAL')
        self.userenv=system/'userenv.dll'
        self.userenv.write_bytes(self.images[0])

    def tearDown(self):
        self.temporary.cleanup()

    def install(self,builtin=False,gui=True):
        host.install(self.bin,self.original,builtin,gui_original=self.userenv if gui else None)

    def assert_pristine_runtime(self):
        self.assertEqual(self.original.read_bytes(),b'UNMODIFIED MF ORIGINAL')
        self.assertEqual(self.userenv.read_bytes(),self.images[0])

    def assert_unstaged(self):
        self.assertFalse((self.bin/host.MARK).exists())
        self.assertFalse(any((self.root/name).exists() for name in host.NAMES|host.GUI_NAMES))

    def launcher(self):
        panel=self.root/'we video package'
        (panel/'video').mkdir(parents=True)
        (panel/'gui').mkdir()
        for name in ('launch.sh','panelhost.exe'):
            shutil.copyfile(ROOT/name,panel/name)
        shutil.copyfile(ROOT/'video/we_video_engine.dll',panel/'video/we_video_engine.dll')
        shutil.copyfile(ROOT/'gui/probe.exe',panel/'gui/probe.exe')
        for name in ('launcher.exe','wallpaper64.exe'):(self.root/name).touch()
        self.panel=panel
        self.capture=self.base/'proton-capture.json'
        self.fake=self.base/'fake proton.py'
        self.fake.write_text(
            'import json,os,sys\n'
            'from pathlib import Path\n'
            "keys=('WINEDLLOVERRIDES','PROTON_LOG','PROTON_LOG_DIR','WINEDEBUG')\n"
            "Path(os.environ['CAPTURE']).write_text(json.dumps({'args':sys.argv[1:],'env':{k:os.environ.get(k) for k in keys}}))\n"
            "if any(x.endswith('/gui/probe.exe') for x in sys.argv):\n"
            " print('GUI_USERENV_PROBE '+('FAIL' if os.environ.get('FAKE_EXIT') else 'PASS'))\n"
            "sys.exit(int(os.environ.get('FAKE_EXIT','0')))\n")

    def launch(self,*flags,expected=0,extra=None):
        self.capture.unlink(missing_ok=True)
        env=dict(os.environ,SteamAppId='431960',CAPTURE=str(self.capture),
                 WINEDLLOVERRIDES='foo,USERENV.dll,mfmediaengine=b;bar=n;we_video_engine=b;MFReadWrite.dll=b',
                 PROTON_LOG='old',PROTON_LOG_DIR='old',WINEDEBUG='+all')
        env.update(extra or {})
        result=sp.run(['bash',self.panel/'launch.sh',*flags,sys.executable,self.fake,
                       'runtime argument with spaces','waitforexitandrun',self.root/'launcher.exe',
                       '-run','wallpaper64.exe'],env=env,cwd=self.root,text=True,
                      capture_output=True,timeout=10)
        self.assertEqual(result.returncode,expected,result.stdout+result.stderr)
        return json.loads(self.capture.read_text()) if self.capture.exists() else None

    def test_pair_layouts_preserve_exports_original_and_removal(self):
        original=read_exports(self.images[0])
        for builtin in (False,True):
            self.install(builtin)
            names=(host.CLASSIC if builtin else host.NAMES)|host.GUI_NAMES
            metadata=json.loads((self.bin/host.MARK).read_text())
            self.assertEqual(set(metadata),names)
            self.assertTrue(host.valid_manifest(metadata))
            for name,value in metadata.items():
                self.assertEqual(value,hashlib.sha256((self.root/name).read_bytes()).hexdigest())
            self.assertEqual((self.bin/'we_userenv_orig.dll').read_bytes(),self.images[0])
            proxy=read_exports((self.bin/'userenv.dll').read_bytes())
            self.assertEqual({n:o for n,o in proxy['names'].items() if n!=SYMBOL},original['names'])
            for i,value in enumerate(original['functions']):
                self.assertEqual(proxy['functions'][i],f"{ALIAS}.#{original['base']+i}" if value else 0)
            self.assertEqual(proxy['functions'][137],ALIAS+'.#138')
            self.assertIn(SYMBOL,proxy['names'])
            self.assert_pristine_runtime()
            host.remove(self.bin)
            self.assert_unstaged()

    def test_existing_api_uses_legacy_layout(self):
        self.userenv.write_bytes(self.images[1])
        self.install()
        self.assertEqual(set(json.loads((self.bin/host.MARK).read_text())),host.NAMES)
        self.assertFalse(any((self.root/name).exists() for name in host.GUI_NAMES))
        self.assertEqual(self.userenv.read_bytes(),self.images[1])
        host.remove(self.bin)

    def test_runtime_source_preference_and_missing(self):
        fallback=self.base/'runtime/mfreadwrite.dll'
        fallback.parent.mkdir()
        fallback.write_bytes(b'BASE')
        alternate=fallback.with_name('userenv.dll')
        alternate.write_bytes(self.images[0])
        self.assertEqual(host.gui_source(self.prefix,fallback),self.userenv)
        self.userenv.unlink()
        self.assertEqual(host.gui_source(self.prefix,fallback),alternate)
        alternate.unlink()
        self.assertIsNone(host.gui_source(self.prefix,fallback))

    def test_recover_valid_and_partial_session(self):
        from gui.bridge import UiPatch
        ui=UiPatch(self.root)
        with mock.patch.object(host,'running_we',return_value=None):
            self.install()
            (self.bin/'mfreadwrite.dll').unlink()
            self.assertTrue(host.recover(self.bin,ui))
            self.assertFalse(host.recover(self.bin,ui))
            self.assert_unstaged()
            self.assert_pristine_runtime()

    def test_recover_no_marker_and_foreign_file(self):
        from gui.bridge import UiPatch
        ui=UiPatch(self.root)
        dll=self.root/'mfmediaengine.dll'
        dll.write_bytes(b'FOREIGN')
        self.assertFalse(host.recover(self.bin,ui))
        with self.assertRaises(FileExistsError):self.install()
        self.assertEqual(dll.read_bytes(),b'FOREIGN')

    def test_recover_live_process_and_mismatch(self):
        from gui.bridge import UiPatch
        ui=UiPatch(self.root)
        self.install()
        with mock.patch.object(host,'running_we',return_value='wallpaper64.exe'):
            with self.assertRaisesRegex(RuntimeError,'masih aktif'):host.recover(self.bin,ui)
        dll=self.root/'mfmediaengine.dll'
        dll.write_bytes(b'CHANGED')
        with mock.patch.object(ui,'restore') as restore:
            with self.assertRaisesRegex(RuntimeError,'File berubah'):host.recover(self.bin,ui)
            restore.assert_not_called()
        self.assertTrue(all((self.root/n).exists() for n in host.NAMES|host.GUI_NAMES))
        self.assertEqual(dll.read_bytes(),b'CHANGED')

    def test_process_names(self):
        d=self.base/'1234'
        d.mkdir()
        (d/'comm').write_text('WallpaperUI.exe')
        self.assertEqual(host.running_we(self.base),'wallpaperui.exe')
        (d/'comm').write_text('wine64')
        (d/'cmdline').write_bytes(b'wine64\0C:\\Game\\Wallpaper64.exe\0')
        self.assertEqual(host.running_we(self.base),'wallpaper64.exe')
        (d/'cmdline').write_bytes(b'wine64\0another.exe\0')
        self.assertIsNone(host.running_we(self.base))

    def test_case_insensitive_collisions_and_symlink_are_untouched(self):
        for name in ('USERENV.DLL','WE_USERENV_ORIG.dll'):
            path=self.bin/name
            path.write_bytes(b'FOREIGN')
            with self.assertRaises(FileExistsError):self.install()
            self.assertEqual(path.read_bytes(),b'FOREIGN')
            self.assertFalse((self.bin/host.MARK).exists())
            path.unlink()
        link=self.bin/'userenv.dll'
        link.symlink_to(self.userenv)
        with self.assertRaises(FileExistsError):self.install()
        self.assertTrue(link.is_symlink())
        link.unlink()
        self.assert_unstaged()
        self.assert_pristine_runtime()

    def test_mutated_gui_file_prevents_all_removal(self):
        self.install()
        for name in host.GUI_NAMES:
            path=self.root/name
            old=path.read_bytes()
            path.write_bytes(b'MUTATED')
            with self.assertRaises(RuntimeError):host.remove(self.bin)
            self.assertTrue(all((self.root/n).is_file() for n in host.NAMES|host.GUI_NAMES))
            path.write_bytes(old)
        host.remove(self.bin)
        self.assert_unstaged()
        self.assert_pristine_runtime()

    def test_partial_or_unknown_manifests_never_remove(self):
        self.install()
        marker=self.bin/host.MARK
        valid=json.loads(marker.read_text())
        variants=[{k:v for k,v in valid.items() if k!='bin/we_userenv_orig.dll'},
                  dict(valid,extra='0'*64),
                  {k:('bad' if k=='bin/userenv.dll' else v) for k,v in valid.items()}]
        for invalid in variants:
            marker.write_text(json.dumps(invalid))
            with self.assertRaises(ValueError):host.remove(self.bin)
            self.assertTrue(all((self.root/n).is_file() for n in host.NAMES|host.GUI_NAMES))
        marker.write_text(json.dumps(valid))
        host.remove(self.bin)

    def test_gui_copy_error_rolls_back_entire_install(self):
        real=Path.open
        def fail_alias(path,*args,**kwargs):
            mode=args[0] if args else kwargs.get('mode','r')
            if path==self.bin/'we_userenv_orig.dll' and mode=='xb':
                raise OSError('injected GUI staging failure')
            return real(path,*args,**kwargs)
        with mock.patch.object(Path,'open',fail_alias):
            with self.assertRaises(OSError):self.install()
        self.assert_unstaged()
        self.assert_pristine_runtime()

    def test_gui_hash_mismatch_rolls_back_completed_pair(self):
        real=host.digest
        def bad_hash(path):
            return '0'*64 if path==self.bin/'we_userenv_orig.dll' else real(path)
        with mock.patch.object(host,'digest',bad_hash):
            with self.assertRaises(OSError):self.install()
        self.assert_unstaged()
        self.assert_pristine_runtime()

    def test_marker_write_failure_rolls_back_and_race_preserves_foreign(self):
        with mock.patch.object(host.json,'dump',side_effect=OSError('disk full')):
            with self.assertRaises(OSError):self.install()
        self.assert_unstaged()
        real=Path.open
        marker=self.bin/host.MARK
        def marker_race(path,*args,**kwargs):
            mode=args[0] if args else kwargs.get('mode','r')
            if path==marker and mode=='x':
                with real(marker,'w') as f:f.write('FOREIGN MARKER')
                raise FileExistsError('simulated racing installer')
            return real(path,*args,**kwargs)
        with mock.patch.object(Path,'open',marker_race):
            with self.assertRaises(FileExistsError):self.install()
        self.assertEqual(marker.read_text(),'FOREIGN MARKER')
        self.assertFalse(any((self.root/n).exists() for n in host.NAMES|host.GUI_NAMES))

    def test_malformed_runtime_fails_before_staging(self):
        self.userenv.write_bytes(b'not a PE file')
        with self.assertRaises(ValueError):self.install()
        self.assert_unstaged()

    def test_explicit_diagnostics_on_previous_gui_exit(self):
        self.install()
        self.launcher()
        (self.panel/'session.log').write_text('1 ms | GUI exit code = 3221226505\n')
        self.assertIsNone(self.launch()['env']['PROTON_LOG'])
        data=self.launch('--debug')
        self.assertEqual(data['env']['PROTON_LOG'],'1')
        self.assertIn('+seh', data['env']['WINEDEBUG'])
        self.assertNotIn('--no-sandbox',data['args'])
        self.assertIsNone(self.launch('--quiet')['env']['PROTON_LOG'])
        (self.panel/'session.log').write_text('1 ms | GUI exit code = 0\n')
        self.assertIsNone(self.launch()['env']['PROTON_LOG'])
        host.remove(self.bin)

    def test_wrapper_merges_overrides_and_defaults_to_quiet(self):
        self.install()
        self.launcher()
        data=self.launch()
        self.assertEqual(data['env']['WINEDLLOVERRIDES'],
                         'foo=b;bar=n;we_video_engine=n;mfmediaengine=b;mfreadwrite=n,b;userenv=n,b')
        self.assertEqual(data['args'][:2],['runtime argument with spaces','waitforexitandrun'])
        self.assertEqual(data['args'][2],str(self.panel/'panelhost.exe'))
        self.assertNotIn(str(self.panel/'gui/probe.exe'),data['args'])
        self.assertIsNone(data['env']['PROTON_LOG'])
        self.assertEqual(data['env']['WINEDEBUG'],'-all')
        data=self.launch('--debug')
        self.assertEqual(data['env']['PROTON_LOG'],'1')
        self.assertEqual(data['env']['PROTON_LOG_DIR'],str(self.panel))
        self.assertIn('+seh',data['env']['WINEDEBUG'])
        self.assertNotIn(',+mfplat',data['env']['WINEDEBUG'])
        self.assertIn('GUI bridge active',(self.panel/'launch.log').read_text())
        quiet=self.launch('--quiet')
        self.assertIsNone(quiet['env']['PROTON_LOG'])
        self.assertIsNone(quiet['env']['PROTON_LOG_DIR'])
        self.assertEqual(quiet['env']['WINEDEBUG'],'-all')
        trace=self.launch('--trace-media')
        self.assertIn(',+mfplat',trace['env']['WINEDEBUG'])
        host.remove(self.bin)

    def test_wrapper_refuses_changed_missing_symlinked_or_partial_pair(self):
        self.install()
        self.launcher()
        proxy=self.bin/'userenv.dll'
        original=proxy.read_bytes()
        proxy.write_bytes(b'CHANGED')
        self.assertIsNone(self.launch(expected=2))
        proxy.unlink()
        self.assertIsNone(self.launch(expected=2))
        proxy.symlink_to(self.userenv)
        self.assertIsNone(self.launch(expected=2))
        proxy.unlink()
        proxy.write_bytes(original)
        marker=self.bin/host.MARK
        valid=marker.read_text()
        partial=json.loads(valid)
        partial.pop('bin/we_userenv_orig.dll')
        marker.write_text(json.dumps(partial))
        self.assertIsNone(self.launch(expected=2))
        marker.write_text(valid)
        host.remove(self.bin)

    def test_wrapper_does_not_manage_unlisted_foreign_pair(self):
        self.install(gui=False)
        self.launcher()
        for name in host.GUI_NAMES:(self.root/name).write_bytes(b'FOREIGN')
        data=self.launch()
        self.assertEqual(data['env']['WINEDLLOVERRIDES'],
                         'foo,USERENV.dll=b;bar=n;we_video_engine=n;mfmediaengine=b;mfreadwrite=n,b')
        self.assertIn('outside the managed manifest',(self.panel/'launch.log').read_text())
        self.assertIsNone(self.launch('--probe-gui',expected=2))
        host.remove(self.bin)
        for name in host.GUI_NAMES:self.assertEqual((self.root/name).read_bytes(),b'FOREIGN')

    def test_probe_is_explicit_uses_same_proton_and_preserves_exit_status(self):
        self.install()
        self.launcher()
        data=self.launch('--probe-gui')
        self.assertEqual(data['args'][:2],['runtime argument with spaces','waitforexitandrun'])
        self.assertEqual(data['args'][2],str(self.panel/'gui/probe.exe'))
        self.assertEqual(data['args'][3],'Z:'+str(self.bin/'userenv.dll').replace('/','\\'))
        self.assertEqual(len(data['args']),4)
        self.assertIn('GUI_USERENV_PROBE PASS',(self.panel/'gui/probe.log').read_text())
        self.launch('--probe-gui',expected=7,extra={'FAKE_EXIT':'7'})
        self.assertIn('GUI_USERENV_PROBE FAIL',(self.panel/'gui/probe.log').read_text())
        host.remove(self.bin)


if __name__=='__main__':
    unittest.main()
