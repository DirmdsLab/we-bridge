"""Run the same COM object through an export, including the return to preview."""
import sys,os,subprocess as sp,threading,tempfile,time,struct
from pathlib import Path
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import decoder
def wait(name):
    for _ in range(1800):
        if Path(name).exists():return
        if app.poll() is not None:break
        time.sleep(.01)
    raise RuntimeError(name)
def check(size,rate):
    with decoder._guard:
        m=next(iter(decoder._profiles.values()))
        assert struct.unpack_from('<4I',m,8)==(*size,rate,1)
        assert struct.unpack_from('<2I',m,80)==(3840,2160)
with tempfile.TemporaryDirectory() as tmp:
    os.chdir(tmp)
    decoder.LOG=Path(tmp)/'decoder.log'
    src=(root/'video/mock.c').read_text().replace('./mfmediaengine.dll','./wallpaper64.exe')
    src=src.replace('d[0]=160;d[1]=90','d[0]=3840;d[1]=2160').replace('assert(pitch==640);','assert(pitch==15360);assert(p[3840*2160*4-2]>245);')
    src=src[:src.index(' if(rgba){if(uploaded')]+ ' assert(p[2]>245);'+src[src.index(' uploaded++;'):]
    src=src[:src.index('assert(w==160',src.index('int main()'))]+'''
    assert(w==3840&&h==2160);
    for(int i=0;i<3;i++){
        char file[]="go0";file[2]+=i;
        while(access(file,F_OK))usleep(1000);
        Q ts=0;
        assert(!e->v[44](e,&ts));
        assert(!e->v[43](e,&texture,NULL,NULL,NULL));
        go(e,40,&w,&h);assert(w==3840&&h==2160);
        file[0]='o';file[1]='k';fclose(fopen(file,"w"));
    }
    while(access("end",F_OK))usleep(1000);
    assert(uploaded==3);go(e,42);go(e,2);go(b,2);go(a,2);fclose(src);return 0;
    }'''
    Path('mock.c').write_text(src)
    sp.run(['gcc','-mabi=ms','-mno-red-zone','-fshort-wchar','-ffreestanding','-fno-stack-protector','-fpie','-Os','-c',root/'video/engine.c','-o','e.o'],check=True)
    sp.run(['gcc','-fshort-wchar','mock.c','e.o','-o','mock'],check=True)
    sp.run(['ffmpeg','-loglevel','error','-f','lavfi','-i','color=red:s=3840x2160:r=30:d=0.5','-c:v','libx264','-threads','3','-preset','ultrafast','test.mp4'],check=True)
    stop=threading.Event()
    t=threading.Thread(target=decoder.watch,args=([Path.cwd()],stop),daemon=True)
    app=sp.Popen(['./mock'])
    Path('session.log').write_text(f'Tracking renderer PID = {app.pid}\n')
    t.start()
    try:
        Path('go0').touch();wait('ok0');check((960,540),20)
        with decoder.exporting():
            Path('go1').touch();wait('ok1');check((3840,2160),30)
        Path('go2').touch();wait('ok2');check((960,540),20)
        Path('end').touch();assert app.wait(timeout=10)==0
    finally:
        if app.poll() is None:app.kill();app.wait()
        stop.set();t.join()
    assert not decoder._profiles
    print('OK same engine 540p -> 4K -> 540p')
