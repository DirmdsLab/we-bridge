"""v12 durable GUI Share JSON sync without modifying media executables."""
import importlib.util
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('settings_sync', ROOT/'settings_sync.py')
ss=importlib.util.module_from_spec(spec)
spec.loader.exec_module(ss)


class SettingsSyncTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.steamapps=Path(self.tmp.name)/'steamapps'
        self.root=self.steamapps/'common/wallpaper_engine'
        (self.root/'we-bridge').mkdir(parents=True)
        self.wp='S:/steamapps/workshop/content/431960/3846983554/scene.pkg'
        (self.steamapps/'workshop/content/431960/3846983554').mkdir(parents=True)
        p=self.steamapps/'workshop/content/431960/3846983554/project.json'
        p.write_text(json.dumps({'general':{'properties':{
            'breathe':{'type':'bool','value':True},
            'speed':{'type':'slider','min':0,'max':20,'value':10},
            'schemecolor':{'type':'color','value':'0 0 0'},
            'text':{'type':'text','value':'Welcome'},
            'combo':{'type':'combo','options':[{'label':'One','value':'1'},{'label':'Two','value':'2'}]},
        }}}))
        self.config = {
            'steamuser': {
                'general': {
                    'wallpaperconfig': {'selectedwallpapers': {'Monitor0': {'file': self.wp}}}
                },
                'wproperties': {
                    'S:/steamapps/workshop/content/431960/123456789/scene.pkg': {
                        'Monitor0': {'volume': 100}
                    }
                },
                'version': 4,
            },
            'root': 123,
        }
        self.write_config()

    def write_config(self):
        (self.root/'config.json').write_text(json.dumps(self.config))

    def read_config(self):
        return json.loads((self.root/'config.json').read_text())

    def test_gui_settings_survive_we_overwrite_and_keep_unrelated(self):
        path,n=ss.save(self.root,ss.unpack_share(json.loads('{"breathe":false,"speed":4.5}')))
        self.assertEqual(path,self.wp)
        self.assertEqual(n,2)
        d=self.read_config()
        self.assertEqual(d['steamuser']['wproperties'][self.wp]['Monitor0'],{'breathe':False,'speed':4.5})
        self.assertEqual(d['root'],123)
        self.assertEqual(d['steamuser']['wproperties']['S:/steamapps/workshop/content/431960/123456789/scene.pkg']['Monitor0']['volume'],100)
        backups=list((self.root/'config_backups/we-bridge').glob('*.json'))
        self.assertEqual(len(backups),1)
        self.assertEqual(backups[0].read_text(), json.dumps(self.config))
        self.write_config()  # WE overwrites wproperties when closing GUI.
        self.assertEqual(ss.repair_once(self.root),2)
        self.assertEqual(self.read_config()['steamuser']['wproperties'][self.wp]['Monitor0']['breathe'],False)
        self.assertEqual(ss.repair_once(self.root),0)

    def test_gui_all_property_types(self):
        o=ss.unpack_share(json.loads('''{"properties":{"breathe":{"value":false},"speed":{"value":0},"text":{"value":"abc"},"combo":{"value":"2"},"schemecolor":"1 0 0"}}'''))
        self.assertEqual(len(o),5)
        ss.save(self.root,o)
        self.assertEqual(self.read_config()['steamuser']['wproperties'][self.wp]['Monitor0'],o)

    def test_subsequent_full_share_removes_stale_overrides(self):
        ss.save(self.root,{'breathe':False,'speed':2})
        ss.save(self.root,{'speed':3})
        values=self.read_config()['steamuser']['wproperties'][self.wp]['Monitor0']
        self.assertNotIn('breathe',values)
        self.assertEqual(values['speed'],3)
        ss.repair_once(self.root)
        self.assertNotIn('breathe',self.read_config()['steamuser']['wproperties'][self.wp]['Monitor0'])

    def test_wrong_types_or_range_never_touch_config(self):
        previous=(self.root/'config.json').read_bytes()
        for data in ({'breathe':1},{'speed':-3},{'speed':22},{'combo':'3'},{'unknown':'bad'},{'schemecolor':[]},{'speed':False}):
            with self.subTest(data=data):
                with self.assertRaises(ss.SyncError):ss.save(self.root,data)
                self.assertEqual((self.root/'config.json').read_bytes(),previous)
        self.assertFalse(ss.state_path(self.root).exists())

    def test_json_duplicate_and_unsafe_values(self):
        for data in (b'{"breathe":true,"breathe":false}',b'{"breathe":[true]}',b'{"speed":NaN}',b'[]'):
            with self.subTest(data=data):
                with self.assertRaises(ss.SyncError):ss.unpack_share(ss.parse_json(data))

    def test_state_forget_without_touching_config(self):
        ss.save(self.root,{'breathe':False})
        current=(self.root/'config.json').read_bytes()
        ss.main(['forget','--we',str(self.root),'--all'])
        self.assertFalse(ss.state_path(self.root).exists())
        self.assertEqual((self.root/'config.json').read_bytes(),current)

    def test_host_watcher_repairs_subsequent_we_writes(self):
        ss.save(self.root,{'breathe':False})
        stop=threading.Event()
        thread=threading.Thread(target=ss.watch_in_host,args=(self.root,stop),daemon=True)
        thread.start()
        try:
            time.sleep(1.1)
            self.write_config()
            for _ in range(35):
                if self.wp in self.read_config()['steamuser']['wproperties']:break
                time.sleep(.1)
            self.assertIn(self.wp,self.read_config()['steamuser']['wproperties'])
        finally:
            stop.set();thread.join(2)

    def test_status_and_monitor(self):
        self.assertEqual(ss.selected(self.config,'Monitor0'),self.wp)
        with self.assertRaises(ss.SyncError):ss.selected(self.config,'Monitor99')
        self.assertEqual(ss.main(['status','--we',str(self.root)]),0)

    def test_symlink_config_refused(self):
        cfg=self.root/'config.json'
        backup=self.root/'config-safe.json'
        cfg.rename(backup);cfg.symlink_to(backup)
        with self.assertRaises(ss.SyncError):ss.save(self.root,{'breathe':False})


if __name__=='__main__':unittest.main()
