"""WinEvent-to-wproperties integration tests; real CEF event emission requires user runtime."""
import importlib.util
import json
import tempfile
import time
import threading
import unittest
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import settings_auto as auto
import settings_sync as ss


def event(name, val='',event=auto.STATE_CHANGE,role=auto.CHECK, state=0):
    def enc(s):return s.encode('utf-16-be').hex()
    return (f'{event:04x}\t{role:04x}\t{state:08x}\t{enc(name)}\t{enc(val)}\n').encode()


class AutoTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)/'steamapps/common/wallpaper_engine'
        self.root.mkdir(parents=True)
        self.src=self.root.parent.parent/'workshop/content/431960/3846983554'
        self.src.mkdir(parents=True)
        (self.root/'we-bridge').mkdir()
        self.path='S:/steamapps/workshop/content/431960/3846983554/scene.pkg'
        project={'title':'My Animated Cat','type':'scene','general':{'properties':{
            'breathe':{'type':'bool','text':'Breathe','value':True},
            'headspeed':{'type':'slider','text':'Head Speed','value':3,'min':0,'max':15},
            'daytime':{'type':'combo','text':'Time of Day','value':'1',
                       'options':[{'value':'1','label':'Day'},{'value':'2','label':'Night'}]},
            'tint':{'type':'color','text':'Tint Color','value':'1 1 1'},
            'note':{'type':'text','text':'Note','value':'Hi'},
        }}}
        (self.src/'project.json').write_text(json.dumps(project))
        self.original={'steamuser':{'general':{'wallpaperconfig':{
            'selectedwallpapers':{'Monitor0':{'file':self.path}}}},'wproperties':{}}}
        (self.root/'config.json').write_text(json.dumps(self.original))

    def config(self):return json.loads((self.root/'config.json').read_text())

    def test_parse_utf16_and_malformed(self):
        self.assertEqual(auto.parse_event(event('Breathe')), (auto.STATE_CHANGE,auto.CHECK,0,'Breathe',''))
        self.assertEqual(auto.parse_event(event('色彩','1 0 0'))[-2:],('色彩','1 0 0'))
        with self.assertRaises(ValueError):auto.parse_event(b'a\tb\tc\tnot-hex\t\n')
        with self.assertRaises(ValueError):auto.parse_event(event('a'*2500))

    def test_bool_and_slider_and_combo(self):
        resolver=auto.EventResolver(self.root)
        target=resolver.target('Breathe',auto.CHECK,auto.STATE_CHANGE,0,'')
        self.assertEqual(target,(self.path,'Monitor0','breathe',False,False))
        ss.save_delta(self.root,*target[:3],target[3],reset=target[4])
        self.assertIs(self.config()['steamuser']['wproperties'][self.path]['Monitor0']['breathe'],False)
        target=resolver.target('Head Speed',auto.SLIDER,auto.VALUE_CHANGE,0,'2.5')
        self.assertEqual(target[2:],('headspeed',2.5,False))
        ss.save_delta(self.root,*target[:3],target[3],reset=target[4])
        target=resolver.target('Time of Day',auto.COMBO,auto.SELECTION,0,'Night')
        self.assertEqual(target[3],'2')
        ss.save_delta(self.root,*target[:3],target[3],reset=target[4])
        self.assertEqual(self.config()['steamuser']['wproperties'][self.path]['Monitor0'],
                         {'breathe':False,'headspeed':2.5,'daytime':'2'})

    def test_default_resets_previous(self):
        ss.save_delta(self.root,self.path,'Monitor0','breathe',False)
        reset=auto.EventResolver(self.root).target('Breathe',auto.CHECK,auto.STATE_CHANGE,16,'')
        self.assertTrue(reset[4]);ss.save_delta(self.root,*reset[:3],reset[3],reset=reset[4])
        self.assertNotIn('breathe',self.config()['steamuser']['wproperties'][self.path]['Monitor0'])
        self.assertEqual(ss.repair_once(self.root),0)

    def test_failclosed_wrong_label_invalid_value_and_ambiguous_monitor(self):
        r=auto.EventResolver(self.root)
        self.assertIsNone(r.target('Unrecognized',auto.SLIDER,auto.VALUE_CHANGE,0,'3'))
        self.assertIsNone(r.target('Head Speed',auto.SLIDER,auto.VALUE_CHANGE,0,'1000'))
        self.assertIsNone(r.target('Head Speed',auto.SLIDER,auto.VALUE_CHANGE,0,'nan'))
        self.assertIsNone(r.target('Breathe',auto.SLIDER,auto.VALUE_CHANGE,0,'0'))
        cfg=self.config();cfg['steamuser']['general']['wallpaperconfig']['selectedwallpapers']['Monitor1']={'file':self.path}
        (self.root/'config.json').write_text(json.dumps(cfg))
        self.assertIsNone(r.target('Breathe',auto.CHECK,auto.STATE_CHANGE,0,''))
        self.assertFalse((self.root/'we-bridge/.settings.json').exists())

    def test_unique_selection_project_title(self):
        other=self.root.parent.parent/'workshop/content/431960/3859990000';other.mkdir()
        (other/'project.json').write_text(json.dumps({'title':'Other Cool Wallpaper','type':'scene',
            'general':{'properties':{'breathe':{'type':'bool','text':'Breathe','value':True}}}}))
        r=auto.EventResolver(self.root)
        self.assertEqual(r.selection('Other Cool Wallpaper'),'3859990000')
        self.assertIn('3859990000',r.target('Breathe',auto.CHECK,auto.STATE_CHANGE,0,'')[0])

    def test_tail_partial_and_restart(self):
        p=self.root/'we-bridge/gui-events.log'
        tail=auto.EventTail(p)
        p.write_bytes(event('Breathe')[:10])
        self.assertEqual(tail.read(),[])
        with p.open('ab') as f:f.write(event('Breathe')[10:])
        self.assertEqual(len(tail.read()),1)
        p.write_bytes(event('Head Speed','2.5',auto.VALUE_CHANGE,auto.SLIDER))
        self.assertEqual(len(tail.read()),1)

    def test_background_autosaves_without_clipboard(self):
        stop=threading.Event();notices=[]
        t=threading.Thread(target=auto.watch_in_host,args=(self.root,stop,lambda *a:notices.append(a)),daemon=True)
        t.start();time.sleep(.30)
        events=self.root/'we-bridge/gui-events.log'
        events.write_bytes(event('Breathe')+event('Head Speed','8',auto.VALUE_CHANGE,auto.SLIDER))
        deadline=time.monotonic()+5
        while time.monotonic()<deadline:
            cfg=self.config()['steamuser']['wproperties'].get(self.path,{}).get('Monitor0',{})
            if cfg.get('breathe') is False and cfg.get('headspeed')==8:break
            time.sleep(.1)
        else:self.fail('automatic event watcher did not persist both settings')
        stop.set();t.join(3)
        state=json.loads((self.root/'we-bridge/auto-status.json').read_text()) if (self.root/'we-bridge/auto-status.json').exists() else {}
        self.assertGreaterEqual(len(notices),2)
        self.assertEqual(ss.repair_once(self.root),0)

    def test_migration_keeps_v12_unmodified(self):
        previous=self.root/'we-video-v12';previous.mkdir()
        data={'schema':1,'overrides':{self.path:{'Monitor0':{'breathe':False}}}}
        raw=json.dumps(data)
        (previous/'.settings-v12.json').write_text(raw)
        self.assertTrue(ss.migrate_from_v12(self.root))
        self.assertEqual(ss.read_shadow(self.root),data['overrides'])
        self.assertFalse(ss.migrate_from_v12(self.root))
        self.assertEqual((previous/'.settings-v12.json').read_text(),raw)

    def test_export_flush_stale_close_restart_and_reset(self):
        C=lambda:auto.Coordinator(self.root,lambda *a:None)
        c=C()
        c.open_events()
        f=c.tail.path
        self.assertEqual(f.stat().st_mode&0o777,0o600)
        f.write_bytes(b'SESSION\n'+event('Breathe')+event('Head Speed','8',auto.VALUE_CHANGE,auto.SLIDER))
        self.assertTrue(c.flush())
        expected={'breathe':False,'headspeed':8}
        self.assertEqual(self.config()['steamuser']['wproperties'][self.path]['Monitor0'],expected)
        (self.root/'config.json').write_text(json.dumps(self.original))
        self.assertTrue(c.flush())
        self.assertEqual(self.config()['steamuser']['wproperties'][self.path]['Monitor0'],expected)
        c.close_events()
        self.assertFalse(f.exists())
        (self.root/'config.json').write_text(json.dumps(self.original))
        d=C()
        self.assertEqual(self.config()['steamuser']['wproperties'][self.path]['Monitor0'],expected)
        f.write_bytes(event('Breathe',state=16))
        self.assertTrue(d.flush())
        self.assertIs(ss.read_shadow(self.root)[self.path]['Monitor0']['breathe'],True)

    def test_native_scalar_without_msaa(self):
        c=auto.Coordinator(self.root,lambda *a:None)
        cfg=self.config()
        cfg['steamuser']['wproperties'][self.path]={'Monitor0':{'value':32,'tint':'1 0 1','other':[23]}}
        (self.root/'config.json').write_text(json.dumps(cfg))
        self.assertTrue(c.flush())
        self.assertEqual(c.counts['native_saved'],2)
        self.assertEqual(ss.read_shadow(self.root)[self.path]['Monitor0'],{'value':32,'tint':'1 0 1'})
        self.assertEqual(c.counts['event_count'],0)

    def test_partial_config_retry(self):
        c=auto.Coordinator(self.root,lambda *a:None)
        (self.root/'config.json').write_bytes(b'{')
        c.tail.path.write_bytes(event('Breathe'))
        self.assertFalse(c.flush())
        (self.root/'config.json').write_text(json.dumps(self.original))
        self.assertTrue(c.flush())
        self.assertIs(ss.read_shadow(self.root)[self.path]['Monitor0']['breathe'],False)

    def test_migrate_v13(self):
        prev=self.root/'we-video-v13';prev.mkdir()
        prior=prev/'.settings-v13.json'
        data={'schema':1,'overrides':{self.path:{'Monitor0':{'breathe':False}}}}
        prior.write_text(json.dumps(data))
        auto.Coordinator(self.root,lambda *a:None)
        self.assertEqual(self.config()['steamuser']['wproperties'],data['overrides'])
        self.assertEqual(json.loads(prior.read_text()),data)
        self.assertEqual(ss.id_from_path(r'Z:\steamapps\workshop\content\431960\1234\動画.mp4'),'1234')

if __name__=='__main__':unittest.main()
