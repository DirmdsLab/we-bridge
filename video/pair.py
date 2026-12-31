"""Run two simultaneous scene jobs with interleaved seeks, format changes and shutdown.
The mock dispatches the initial callbacks inline. FFmpeg workers remain concurrent.
"""
import os,subprocess as sp,sys,tempfile,threading
from pathlib import Path
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import decoder
decoder.TEST_PREVIEW=True
with tempfile.TemporaryDirectory() as d:
    os.chdir(d)
    cmd=['gcc','-mabi=ms','-mno-red-zone','-fshort-wchar','-ffreestanding','-fno-stack-protector','-fpie','-Os','-c',root/'video/engine.c','-o','e.o']
    sp.run(cmd,check=True)
    src=(root/'video/mock.c').read_text()
    src=src[:src.index(' if(rgba){if(uploaded')]+'''
 static unsigned a=0,b=0;
 assert(rgba==1);
 if(uploaded%2==0){
    if(a++<20)assert(p[0]>245 && p[2]<10);else assert(p[2]>245 && p[0]<10);
 }else{
    if(b++<20)assert(p[2]>245 && p[0]<10);else assert(p[0]>245 && p[2]<10);
 }
 '''+src[src.index(' uploaded++;'):]
    src=src[:src.index('go(b,3,0,&at,&e);')]+'''
 Obj *layer[2]; rgba=1;
 Id ex={0x83015ead,0xb1e6,0x40d0,{0xa9,0x8a,0x37,0x14,0x5f,0xfe,0x1a,0xd1}};
 for(int j=0;j<2;j++){
    if(j==1)src=fopen("second.mp4","rb");
    go(b,3,22,&at,&e);Obj *ext=NULL;
    go(e,0,&ex,&ext);assert(e==ext);go(ext,45,&s,NULL);go(ext,2);fclose(src);
    U w,h;go(e,40,&w,&h);assert(w==960&&h==540);
    assert(e->v[39](e)==0);
    layer[j]=e;
 }
 assert(events==2&&layer[0]!=layer[1]);
 for(int i=0;i<40;i++){
    Q pts[2]={0,0};int r[2];
    for(int j=0;j<2;j++){
       e=layer[j];int(abi *seek)(H,double)=(void*)e->v[17];
       assert(!seek(e,(i+0.01)/20));
       r[j]=e->v[44](e,&pts[j]);if(i>0)assert(r[j]==1);
    }
    for(int j=0;j<2;j++){
       e=layer[j];
       for(int retry=0;retry<5000&&r[j]==1;retry++){
           usleep(1000);r[j]=e->v[44](e,&pts[j]);
       }
       assert(!r[j]&&pts[j]==i*500000ULL);
       assert(!e->v[43](e,&texture,NULL,NULL,NULL));
    }
 }
 assert(uploaded==80);
 for(int j=0;j<2;j++){e=layer[j];go(e,42);go(e,2);}
 go(b,2);go(a,2);return 0;
 }'''
    Path('pair.c').write_text(src)
    sp.run(['gcc','-O1','-fshort-wchar','pair.c','e.o','-o','mock'],check=True)
    for rate,one,two,out in [(25,'red','blue','test.mp4'),(72,'blue','red','second.mp4')]:
        sp.run(['ffmpeg','-nostdin','-loglevel','error','-f','lavfi','-i',f'color={one}:s=3840x2160:r={rate}:d=1','-f','lavfi','-i',f'color={two}:s=3840x2160:r={rate}:d=1','-filter_complex','[0:v][1:v]concat=n=2:v=1:a=0','-c:v','libx264','-threads','3','-preset','ultrafast',out],check=True)
    stop=threading.Event()
    t=threading.Thread(target=decoder.watch,args=([Path.cwd()],stop),daemon=True)
    t.start()
    try:sp.run(['./mock'],timeout=60,check=True,stdout=sp.DEVNULL)
    finally:stop.set();t.join()
    assert not list(Path.cwd().glob('vt-*'))
    print('OK: two 4K streams 25 + 72 FPS, Preview, RGBA, 80 interleaved uploads and timestamps')
