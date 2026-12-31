"""v15: real Wallpaper Engine color names and native scene RGB preservation.

The media/encoder pipeline is v14 and intentionally unchanged. The FFmpeg
output check in tests/export/check.py verifies actual chroma (not just strings).
"""
import json, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import host
import settings_sync as sync
import settings_auto as auto

class ColorV15(unittest.TestCase):
    def test_native_saturation_key_and_neutral(self):
        self.assertEqual(host.desktop_filters({'wec_e':True,'wec_sa':50}),([],1))
        self.assertEqual(host.desktop_filters({'wec_e':False,'wec_sa':0}),([],1))
        filters,rate=host.desktop_filters({'wec_e':True,'wec_sa':100,'wec_brs':50,'wec_con':50,'wec_hue':50})
        self.assertEqual(rate,1)
        self.assertEqual(filters,['eq=contrast=1.000000:brightness=0.000000:saturation=1.414214'])
        filters,_=host.desktop_filters({'wec_e':True,'wec_sa':0})
        self.assertIn('saturation=0.000000',filters[0])
        # The v14 typo must not silently take precedence over the real WE key.
        self.assertEqual(host.desktop_filters({'wec_e':True,'wec_sa':50,'wec_sat':0}),([],1))
        filters,_=host.desktop_filters({'wec_e':True,'wec_brs':75,'wec_con':75,'wec_hue':100})
        self.assertEqual(len(filters),2)
        self.assertTrue(filters[0].startswith('eq=contrast='))
        self.assertEqual(filters[1],'hue=h=180.000000')

    def test_native_config_has_wec_sa_not_wec_sat(self):
        fixture=Path(__file__).parent/'fixtures/color_native.json'
        doc=json.loads(fixture.read_text())
        found=[v for monitors in doc['steamuser']['wproperties'].values() for v in monitors.values()]
        self.assertTrue(any(entry.get('wec_e') is True and entry.get('wec_sa')==100 for entry in found))
        self.assertTrue(all('wec_sat' not in entry for entry in found))
        self.assertIn('eq=',host.desktop_filters({'wec_e':True,'wec_sa':100})[0][0])

    def test_full_color_persistence_from_host_gui(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/'we-bridge').mkdir()
            p='S:/steamapps/workshop/content/431960/3846983554/scene.pkg'
            entry={'schemecolor':'0.25 0.5 0.75','wec_e':True,'wec_sa':80,
                   'wec_hue':75,'wec_con':40,'wec_brs':60,'breathe':False}
            payload={'session':'test-session','revision':100,
                     'edits':[[p,'Monitor0',entry]],'ticket':None}
            cfg={'steamuser':{'general':{'browser':{'webridgevalues':json.dumps(payload)}}}}
            (root/'config.json').write_text(json.dumps(cfg))
            c=auto.Coordinator(root,lambda *a:None,'test-session')
            self.assertTrue(c.flush())
            saved=json.loads((root/'config.json').read_text())['steamuser']['wproperties'][p]['Monitor0']
            self.assertEqual(saved,entry)
            (root/'config.json').write_text('{"steamuser":{}}')
            c2=auto.Coordinator(root,lambda *a:None,'new-session')
            self.assertEqual(json.loads((root/'config.json').read_text())['steamuser']['wproperties'][p]['Monitor0'],entry)
            self.assertIn('saturation=',host.desktop_filters(entry)[0][0])
            self.assertEqual(c2.counts['restored'],len(entry))

    def test_official_color_is_rgb_normalized(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/'steamapps/common/wallpaper_engine'
            root.mkdir(parents=True)
            (root/'we-bridge').mkdir()
            item=root.parent.parent/'workshop/content/431960/3846983554'
            item.mkdir(parents=True)
            (item/'project.json').write_text(json.dumps({'title':'RGB Test','type':'scene',
                'general':{'properties':{'schemecolor':{'type':'color','value':'1 1 1'}}}}))
            path='S:/steamapps/workshop/content/431960/3846983554/scene.pkg'
            cfg={'steamuser':{'general':{'wallpaperconfig':{'selectedwallpapers':{'Monitor0':{'file':path}}}}}}
            (root/'config.json').write_text(json.dumps(cfg))
            self.assertTrue(sync.validate_value('schemecolor','0.1 0.5 1',sync.project_defs(root,'3846983554')['schemecolor']))
            sync.save_delta(root,path,'Monitor0','schemecolor','0.1 0.5 1')
            self.assertEqual(json.loads((root/'config.json').read_text())['steamuser']['wproperties'][path]['Monitor0']['schemecolor'],'0.1 0.5 1')

if __name__=='__main__':unittest.main()
