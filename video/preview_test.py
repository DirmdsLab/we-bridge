"""Exercise Preview using 4K 25/72 fps clips with real FFmpeg and mock D3D."""
import os,sys,tempfile,subprocess as sp,threading
from pathlib import Path
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import decoder
decoder.TEST_PREVIEW=True
with tempfile.TemporaryDirectory() as d:
    os.chdir(d)
    sp.run(['gcc','-mabi=ms','-mno-red-zone','-fshort-wchar','-ffreestanding','-fno-stack-protector','-fpie','-Os','-c',root/'video/engine.c','-o','e.o'],check=True)
    s=(root/'video/mock.c').read_text().replace('go(b,3,0,&at,&e);','go(b,3,22,&at,&e);')
    s=s[:s.index(' if(rgba){if(uploaded')]+ ' if(uploaded>=20)assert(p[0]>245&&p[2]<10);else assert(p[2]>245&&p[0]<10);'+s[s.index(' uploaded++;'):] 
    s=s[:s.index('assert(w==160',s.index('int main()'))]+'''
    assert(w==960&&h==540);
    for(int i=0;i<40;i++){
      Q ts=0; int(abi *seek)(H,double)=(void*)e->v[17];
      assert(!seek(e,(i+0.01)/20));
      int result=e->v[44](e,&ts);
      if(i>0)assert(result==1);
      for(int retry=0;retry<5000&&result==1;retry++){usleep(1000);result=e->v[44](e,&ts);}
      assert(result==0);assert(!e->v[43](e,&texture,NULL,NULL,NULL));
      assert(ts==i*500000ULL);assert(e->v[44](e,&ts)==1);
    }
    assert(uploaded==40);go(e,42);go(e,2);go(b,2);go(a,2);fclose(src);return 0;
    }'''
    Path('preview.c').write_text(s)
    sp.run(['gcc','-O1','-fshort-wchar','preview.c','e.o','-o','mock'],check=True)
    for rate in (25,72):
        sp.run(['ffmpeg','-y','-nostdin','-loglevel','error','-f','lavfi','-i',f'color=red:s=3840x2160:r={rate}:d=1','-f','lavfi','-i',f'color=blue:s=3840x2160:r={rate}:d=1','-filter_complex','[0:v][1:v]concat=n=2:v=1:a=0','-c:v','libx264','-threads','3','-preset','ultrafast','test.mp4'],check=True)
        stop=threading.Event()
        t=threading.Thread(target=decoder.watch,args=([Path.cwd()],stop),daemon=True)
        t.start()
        try:sp.run(['./mock'],timeout=35,check=True,stdout=sp.DEVNULL)
        finally:stop.set();t.join()
        assert not list(Path.cwd().glob('vt-*'))
        print('OK: 4K',rate,'to 960x540 @20, 40 uploads, correct colors and timestamps')
