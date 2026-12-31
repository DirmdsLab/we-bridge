import json,unittest,sys,tempfile
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import settings_auto as auto
from gui import bridge

class Direct(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.cfg=self.root/'config.json'
        self.cfg.write_text('{"steamuser":{}}')
        self.c=auto.Coordinator(self.root,lambda *args:None,'current')
        self.path='S:/steamapps/workshop/content/431960/3846983554/scene.pkg'
    def update(self,value,revision=1,session='current'):
        data={'session':session,'revision':revision,'edits':[[self.path,'Monitor0',{'breathe':value,'rate':76,'__proto__':1}]]}
        self.cfg.write_text(json.dumps({'steamuser':{'general':{'browser':{'webridgevalues':json.dumps(data)}}}}))
        self.assertTrue(self.c.flush())
    def test_replay_and_stale_write(self):
        self.update(False)
        def check(v):
            p=json.loads(self.cfg.read_text())['steamuser']['wproperties'][self.path]['Monitor0']
            self.assertEqual(p,{'breathe':v,'rate':76})
        check(False)
        self.update(True,2)
        check(True)
        self.update(False)
        check(True)
        self.assertEqual(self.c.counts['gui_saved'],3)
        self.cfg.write_text('{"steamuser":{}}')
        auto.Coordinator(self.root,lambda *args:None,'next')
        check(True)
    def test_reject_previous(self):
        self.update(False,session='other')
        self.assertNotIn('wproperties',json.loads(self.cfg.read_text())['steamuser'])
    def test_guard(self):
        ui=bridge.UiPatch(self.root)
        ui.file.parent.mkdir(parents=True)
        ui.file.write_bytes(b'new UI')
        self.assertFalse(ui.install())
        with patch.object(bridge,'ORIGINAL',bridge.digest(b'new UI')),patch.object(bridge,'transform',return_value=bridge.MARK+b' test'):
            self.assertTrue(ui.install())
            bridge.UiPatch(self.root).restore()
            self.assertEqual(ui.file.read_bytes(),b'new UI')
            self.assertTrue(ui.install())
            ui.file.write_bytes(b'Steam updated')
            with self.assertRaises(ValueError):ui.restore()
            self.assertEqual(ui.file.read_bytes(),b'Steam updated')

    def test_export_is_single_use(self):
        import time
        def send(seq,age=0):
            job=dict(file=self.path,location='Monitor0',sequence=seq,created=int((time.time()-age)*1000),
                     matched=1,skipped=0,values=dict(rate=70))
            self.c.receive_ticket(job,seq)
        send(6)
        self.assertEqual(self.c.export_values(),dict(rate=70))
        send(6)
        self.assertIsNone(self.c.ticket)
        send(7,360)
        self.assertIsNone(self.c.export_values())
        self.assertIsNone(self.c.ticket)

    def test_filter_validation(self):
        import host
        self.assertEqual(host.desktop_filters(dict(wec_e=True,wec_sa=50,rate=100)),([],1))
        self.assertEqual(host.desktop_filters(dict(wec_e=False,wec_sa=0,rate=0)),([],1))
        self.assertEqual(host.desktop_filters(dict(wec_e=True,wec_hue=';foo',rate=True)),([],1))
        self.assertEqual(host.desktop_filters(dict(alignmentfliph=True,rate=200)),(['hflip'],2))

    def test_export_defer_config_only(self):
        self.update(False)
        with self.c.during_encoding():
            self.update(True,2)
            self.assertNotIn('wproperties',json.loads(self.cfg.read_bytes())['steamuser'])
            self.assertTrue(auto.ss.read_shadow(self.root)[self.path]['Monitor0']['breathe'])
            for _ in range(3): self.c.flush(False)
        self.assertTrue(self.c.flush(False))
        restored=json.loads(self.cfg.read_bytes())['steamuser']['wproperties']
        self.assertTrue(restored[self.path]['Monitor0']['breathe'])
