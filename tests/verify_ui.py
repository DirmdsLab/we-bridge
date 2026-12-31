"""Optional test against the exact original file on disk. No account needed."""
import json,tempfile,subprocess as sp,sys
from pathlib import Path
repo=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(repo))
from gui.bridge import UiPatch,SCRIPT,ORIGINAL,digest
from settings_auto import Coordinator
original=(Path(sys.argv[1]) if len(sys.argv)>1 else repo.parent/SCRIPT).read_bytes()
if digest(original)!=ORIGINAL:raise SystemExit('UI berbeda atau host masih aktif.')
with tempfile.TemporaryDirectory() as t:
    root=Path(t)
    (root/'we-bridge').mkdir()
    f=root/SCRIPT
    f.parent.mkdir(parents=True)
    f.write_bytes(original)
    cfg=root/'config.json'
    cfg.write_text('{"steamuser":{}}')
    u=UiPatch(root)
    if not u.install():raise RuntimeError("UI tidak dikenali")
    c=Coordinator(root,print,u.session)
    sp.run(['node','--check',f],check=True)
    s=f.read_text()
    pre=s[:s.index('window.keyPressSanitize=')]
    fn=s[s.index('D.callbackWallpaperPropertyChanged=function'):s.index(',D.isPropertyLabelVisible=')]
    exp=s[s.index('if(u.isExporting){o=angular.copy(d.settings)'):s.index('else for(var e="high"===d.device.preset')]
    norm=s[s.index('function a(e){angular.isObject(e)&&(delete e.alignment,'):s.index('function r(){return d.show4kHint')]
    original_js=original.decode()
    # Compare the entire modal action, including property lookup and native
    # export submission, with the untouched script supplied by the user.
    def modal(text):
        start=text.index('d.ok=function(){_lastShowAdvancedSettings')
        return text[start:text.index('t(function(){s.close()})',start)]
    hook='if(u.isExporting)WEBridgeProps.stage(c,u.location,e,d.device.preset);'
    assert modal(s).count(hook)==1 and modal(s).replace(hook,'')==modal(original_js)
    assert 'WEBridgeProps.prepare(D,L);Oe(T)' in s
    js=pre+"""
    let file='S:/steamapps/workshop/content/431960/3846983554/scene.pkg',location='Monitor0', K=false;
    let D={browserSettings:{},selectedMonitor:{location},currentSelection:{file}}, L={callDeferred:()=>{}};
    const cache=new Map(),localStorage={setItem:(k,v)=>cache.set(k,v),getItem:k=>cache.get(k)};
    const angular={copy:structuredClone,toJson:JSON.stringify,isString:x=>typeof x==='string',isObject:x=>typeof x==='object',forEach:(v,f)=>v.forEach(f)};
    WEBridgeProps.init(D,L);
    """+fn+""";
    D.callbackWallpaperPropertyChanged('breathe',{value:false,type:'bool'});
    D.callbackWallpaperPropertyChanged('rate',{value:73,type:'slider'});
    D.callbackWallpaperPropertyChanged('wec_sa',{value:1.4,type:'slider'});
    D.currentSelection.properties={[location]:{breathe:{value:false,type:'bool'},rate:{value:73},wec_sa:{value:1.4}}};
    D.currentSelection.defaultproperties={breathe:{value:true,type:'bool'}};
    WEBridgeProps.prepare(D,L);
    const res={properties:[{breathe:true,rate:100}]};
    WEBridgeProps.stage([{file}],location,res,"low");
    if(res.properties[0].breathe!==false)throw Error("scene override missing");
    console.log(JSON.stringify({file,location,settings:D.browserSettings}));
    """
    packet=json.loads(sp.check_output(['node','-e',js]))
    cfg.write_text(json.dumps({'steamuser':{'general':{'browser':packet['settings']}}}))
    assert c.flush() and c.counts['gui_saved']==3
    assert c.counts['scene_matched']==1 and c.export_values()==dict(rate=73,wec_sa=1.4)
    assert c.ticket is None
    def check_export():
        # Simulate the native properties response from actual saved values.
        values=json.loads(cfg.read_bytes())['steamuser']['wproperties'][packet['file']][packet['location']]
        assert values==dict(breathe=False,rate=73,wec_sa=1.4)
        request={**values,'keep':84,'alignment':2,'other':{'value':9}}
        invoke="""
        const {file,location,request}=JSON.parse(require('fs').readFileSync(0,'utf8'));
        const angular={copy:structuredClone,isObject:x=>typeof x==='object',forEach:(v,f)=>v.forEach(f)};
        let o,u={isExporting:true,location}, d={device:{preset:'low'},settings:{videofps:'60',videouncroppedpreset:'original',videocropping:'disabled',videoalignment:55}},c=[{file}],m={},t=[request];
        let p={callDeferred:(obj,cmd,items,opts)=>console.log(JSON.stringify({cmd,items,opts}))};
        """+norm+";a(t[0]);"+exp
        result=json.loads(sp.check_output(['node','-e',invoke],input=json.dumps(dict(packet,request=request)).encode()))
        assert result['cmd']=='exportMobilePkg'
        assert result['items'][0]['properties']==dict(breathe=False,keep=84,other=dict(value=9)),result
        assert result['opts']['videofps']=='60' and result['opts']['videouncroppedpreset']=='original'
    check_export()
    cfg.write_text('{"steamuser":{}}')
    c2=Coordinator(root,print,'reopened')
    check_export()
    u.restore()
    assert f.read_bytes()==original
    print('OK actual UI anchors, callback, scrub, export, config, reopen, restore')
