"""Combined Steam wrapper + panel selection + an emulated I420 sink writer."""
from pathlib import Path
import tempfile,sys,time,subprocess as sp,mmap,os,struct,shutil,hashlib,json
src=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(src))
from gui.prepare import SYMBOL,read_exports
from gui.bridge import SCRIPT,ORIGINAL,digest
native=len(sys.argv)==3 and sys.argv[1]=='--native-ui'
frame_count=36 if native else 900
def until(test):
    start=time.monotonic()
    while not test():
        if time.monotonic()-start>40:raise RuntimeError('timeout')
        time.sleep(.001)
with tempfile.TemporaryDirectory() as d:
    home=Path(d)/'test user'
    steam=home/('.local/share/Steam' if native else '.var/app/com.valvesoftware.Steam/.local/share/Steam')
    root=steam/'steamapps/common/wallpaper_engine'
    panel=root/'we-bridge'
    bin=root/'bin'
    bin.mkdir(parents=True)
    panel.mkdir()
    (panel/'reader').mkdir()
    shutil.copy(src/'reader/mfreadwrite.dll',panel/'reader')
    (panel/'video').mkdir()
    shutil.copy(src/'video/mfmediaengine.dll',panel/'video')
    shutil.copy(src/'video/we_video_engine.dll',panel/'video')
    for name in ['export_guard.py','sound.py','decoder.py','settings_sync.py','settings_auto.py','host.py','mfreadwrite.dll','panelhost.exe','launch.sh','report.py']:
        shutil.copy(src/name,panel/name)
    (panel/'gui').mkdir()
    for name in ('prepare.py','bridge.py','properties.js','we_userenv_compat.dll','probe.exe'):
        shutil.copy(src/'gui'/name,panel/'gui'/name)
    for f in [bin/'wallpaperui.exe',root/'launcher.exe',root/'wallpaper64.exe']:
        f.touch()
    ge=steam/'compatibilitytools.d/GE-Proton11-20-x86_64/files/lib64/wine/x86_64-windows'
    ge.mkdir(parents=True)
    shutil.copy(src/'panelhost.exe',ge/'mfreadwrite.dll')
    # Emulate this Proton build's missing API while preserving its other
    # exported names, ordinal-only entries and holes through the app-local pair.
    (ge/'source.s').write_text('.text\n.globl fake\nfake: ret\n')
    (ge/'source.def').write_text('LIBRARY userenv.dll\nEXPORTS\n'
                               'CreateEnvironmentBlock=fake @1\n'
                               'DestroyEnvironmentBlock=fake @3\n'
                               'OrdinalOnly=fake @138 NONAME\n')
    sp.run(['as','--64',ge/'source.s','-o',ge/'source.o'],check=True)
    sp.run(['ld','-mi386pep','--no-insert-timestamp','--dll','--entry','fake',
            ge/'source.def',ge/'source.o','-o',ge/'userenv.dll'],check=True)
    original_userenv=(ge/'userenv.dll').read_bytes()
    if native:
        data=Path(sys.argv[2]).read_bytes()
        assert digest(data)==ORIGINAL
        (root/SCRIPT).parent.mkdir(parents=True)
        (root/SCRIPT).write_bytes(data)
        (root/'config.json').write_text('{"steamuser":{}}')
    env=dict(os.environ,HOME=str(home),SteamAppId='431960',WINEDLLOVERRIDES='example=b')
    fake=home/'proton'
    fake.write_text("""#!/bin/bash
set -eu
[[ "$WINEDLLOVERRIDES" = "example=b;we_video_engine=n;mfmediaengine=b;mfreadwrite=n,b;userenv=n,b" ]]
[[ "$1" = waitforexitandrun && "$2" = "$PWD/we-bridge/panelhost.exe" && "$3" = --we-split-preview-original ]]
[[ "$4" = -run && "$5" = wallpaper64.exe ]]
if [[ -e we-bridge/.ui-state.json ]]; then
    [[ "$#" = 5 ]]
else
    [[ "$#" = 6 && "$6" = --force-renderer-accessibility ]]
fi
[[ -s "$PWD/bin/we_mfbase.dll" && -s "$PWD/bin/mfreadwrite.dll" ]]
[[ -s "$PWD/bin/userenv.dll" && -s "$PWD/bin/we_userenv_orig.dll" ]]
[[ -z "${PROTON_LOG:-}" && "$WINEDEBUG" = -all ]]
""")
    fake.chmod(0o700)
    # A previous host was interrupted while the Wine application was closed.
    abandoned=bin/'we-000000000000000000000001.frames'
    with sp.Popen([sys.executable,panel/'host.py'],env=env,cwd=home) as previous:
        try:
            until(lambda:(panel/'auto-status.json').is_file() or previous.poll() is not None)
            assert previous.poll() is None
            competing=sp.run([sys.executable,panel/'host.py','--remove'],env=env,cwd=home,
                             capture_output=True,timeout=10)
            assert competing.returncode and b'Host lain' in competing.stderr
        finally:
            previous.kill()
            previous.wait(timeout=10)
    assert (root/'mfmediaengine.dll').is_file()
    assert (bin/'.we-video-v1.json').is_file()
    (panel/'auto-status.json').unlink()
    (panel/'decoder.log').rename(panel/'old-decoder.log')
    abandoned.write_bytes(struct.pack('<II',0x57454d31,1)+bytes(8192))
    host=sp.Popen([sys.executable,panel/'host.py'],env=env,cwd=home)
    try:
        until(lambda:(panel/'decoder.log').is_file() or host.poll() is not None)
        assert host.poll() is None
        if native:
            until(lambda:(panel/'auto-status.json').is_file())
            script=(root/SCRIPT).read_text()
            prefix=script[:script.index('window.keyPressSanitize=')]
            # Exercise the patched editor without the vendor runtime.
            js=prefix+"""
            const angular={toJson:JSON.stringify};
            const file="S:/steamapps/workshop/content/431960/3846983554/scene.pkg",location="Monitor0";
            const fields={rate:{value:200},breathe:{value:false},wec_sa:{value:0},wec_e:{value:true}};
            const scope={selectedMonitor:{location},currentSelection:{file,properties:{[location]:fields},
                defaultproperties:{breathe:{value:true},rate:{value:100}}},browserSettings:{}};
            const api={callDeferred(){}};
            WEBridgeProps.init(scope,api);
            WEBridgeProps.prepare(scope,api);
            const packet={properties:[{breathe:true}]};
            WEBridgeProps.stage([{file}],location,packet,"low");
            if(packet.properties[0].breathe!==false)throw Error("stale scene");
            console.log(JSON.stringify({steamuser:{general:{browser:scope.browserSettings}}}));
            """
            (root/'config.json').write_bytes(sp.check_output(['node','-e',js]))
        sp.run(['bash','./we-bridge/launch.sh',fake,'waitforexitandrun',root/'launcher.exe','-run','wallpaper64.exe'],env=env,cwd=root,check=True)
        assert (root/'mfreadwrite.dll').read_bytes()==(src/'reader/mfreadwrite.dll').read_bytes()
        assert (bin/'mfreadwrite.dll').read_bytes()==(src/'mfreadwrite.dll').read_bytes()
        assert (root/'we_mfbase.dll').read_bytes()==(ge/'mfreadwrite.dll').read_bytes()
        assert 'Reader files detected' in (panel/'launch.log').read_text()
        assert 'Writer files detected' in (panel/'launch.log').read_text()
        assert 'GUI bridge active' in (panel/'launch.log').read_text()
        assert (bin/'we_mfbase.dll').read_bytes()==(ge/'mfreadwrite.dll').read_bytes()
        assert (bin/'we_userenv_orig.dll').read_bytes()==original_userenv
        proxy=read_exports((bin/'userenv.dll').read_bytes())
        assert SYMBOL in proxy['names'] and proxy['functions'][137]=='we_userenv_orig.#138'
        job=bin/'we-111111112222222233333333.frames'
        w,h=320,180
        with job.open('w+b') as f:
            f.truncate(4096+w*h*2)
            with mmap.mmap(f.fileno(),0) as mm:
                struct.pack_into('<14I',mm,0,0x57454d31,0,w,h,30,1,int.from_bytes(b'I420','little'),0,0,0,0,0,0,0)
                def state(n):struct.pack_into('<I',mm,4,n)
                def wait(n):until(lambda:mm[4]==n)
                state(1)
                wait(2)
                for i in range(frame_count):
                    data=bytes([32+(i%192)])*(w*h)+bytes([128])*(w*h//2)
                    mm[4096:4096+len(data)]=data
                    struct.pack_into('<II',mm,48,len(data),0)
                    state(3)
                    wait(2)
                state(4)
                wait(5)
        final=Path(str(job)+'.mp4')
        raw=final.read_bytes()
        final.unlink()
        copies=home/'Videos/WE-Exports'
        until(lambda:any(p.stat().st_size==len(raw) for p in copies.glob('*.mp4')))
        copy=next(copies.glob('*.mp4'))
        assert copy.read_bytes()==raw
        x=json.loads(sp.check_output(['ffprobe','-v','error','-of','json','-show_streams',copy]))['streams'][0]
        assert (x['codec_name'],x['nb_frames'],x['r_frame_rate'])==('h264','18' if native else '900','30/1')
        if native:
            report=sp.check_output([sys.executable,src/'report.py','--we',root],text=True)
            assert 'EXPORT desktop 1 filters 1 rate_pct 200' in report,report
            assert 'scene_matched=1' in report and 'read_bytes' in report,report
            assert json.loads((root/'config.json').read_text())['steamuser']['wproperties']
        print('I420,',x['nb_frames'],'frames, 30 FPS, MP4 identical, SHA-256',hashlib.sha256(raw).hexdigest())
    finally:
        host.terminate()
        host.wait(10)
    for n in ('mfmediaengine.dll','mfreadwrite.dll','we_mfbase.dll'):
        assert not (root/n).exists()
    for file in ['mfreadwrite.dll','mfmediaengine.dll','we_mfbase.dll','userenv.dll','we_userenv_orig.dll','.we-video-v1.json']:
        assert not (bin/file).exists()
    assert (ge/'userenv.dll').read_bytes()==original_userenv
    if native:assert digest((root/SCRIPT).read_bytes())==ORIGINAL
    assert abandoned.read_bytes()[4:8]==struct.pack('<I',1)
    print('Combined test passed including interrupted host recovery')
