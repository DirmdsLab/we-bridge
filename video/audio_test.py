"""Test actual FFmpeg and SDL disk output, then switch into a force-muted scene."""
from pathlib import Path
import os,sys,subprocess as sp,tempfile,threading,shutil
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import decoder,sound
os.environ['SDL_AUDIODRIVER']='disk'
os.environ['SDL_DISKAUDIOFILE']='capture.raw'
sound.PLAYER=shutil.which('ffplay')
assert sound.PLAYER
decoder.TEST_PREVIEW=True
with tempfile.TemporaryDirectory() as tmp:
    os.chdir(tmp)
    decoder.LOG=Path('decoder.log')
    s=(root/'video/mock.c').read_text()
    s=s[:s.index(' go(e,45,')].replace('go(b,3,0,&at,&e);','')+'''
    for(int j=0;j<3;j++){
       go(b,3,j==0?18:22,&at,&e);
       go(e,45,&s,NULL);
       assert(e->v[39](e)==(j==0));
       assert(e->v[34](e)==0);
       int(abi *vol)(H,double)=(void*)e->v[37];
       assert(!vol(e,0.5));go(e,32);
       Q ts=0;
       assert(!e->v[44](e,&ts));go(e,43,&texture,NULL,NULL,NULL);
       for(int i=0;i<34;i++){usleep(30000);e->v[44](e,&ts);}
       go(e,35,1);usleep(200000);
       go(e,35,0);
       for(int i=0;i<16;i++){usleep(30000);e->v[44](e,&ts);}
       go(e,33);usleep(150000);go(e,42);go(e,2);
       rewind(src);
    }
    go(b,2);go(a,2);fclose(src);return 0;
}'''
    s=s[:s.index(' if(rgba){if(uploaded')]+s[s.index(' uploaded++;'):]
    Path('test.c').write_text(s)
    sp.run(['gcc','-mabi=ms','-mno-red-zone','-fshort-wchar','-ffreestanding','-fno-stack-protector','-fpie','-Os','-c',root/'video/engine.c','-o','e.o'],check=True)
    sp.run(['gcc','-O1','-fshort-wchar','test.c','e.o','-o','mock'],check=True)
    sp.run(['ffmpeg','-loglevel','error','-f','lavfi','-i','color=red:s=160x90:r=30:d=4','-f','lavfi','-i','sine=f=440:d=4','-c:v','libx264','-c:a','aac','test.mp4'],check=True)
    stop=threading.Event()
    t=threading.Thread(target=decoder.watch,args=([Path.cwd()],stop),daemon=True)
    t.start()
    try:sp.run(['./mock'],timeout=25,check=True)
    finally:stop.set();t.join()
    lines=decoder.LOG.read_text()
    capture=Path('capture.raw').read_bytes()
    assert any(capture), 'No nonzero PCM from SDL'
    print('SDL audio output bytes',len(capture))
    assert 'ERROR' not in lines and 'player exit' not in lines
    assert lines.count('AUDIO start')==2 and '500 1000' in lines
    assert lines.count('AUDIO stopped')==2 and lines.count('AUDIO track 1 force mute 1')==2
    assert not list(Path.cwd().glob('vt-*'))
    print('OK audio start, mute, resume, pause, then two force-muted scenes')
