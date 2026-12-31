import sys,os
sys.path.insert(0,os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
import host
from pathlib import Path
import mmap,tempfile,threading,argparse,time,struct,subprocess as sp
args=argparse.Namespace(flip=False,swap=False)
with tempfile.TemporaryDirectory() as d:
    p=Path(d)/'we-0123456789abcdef00000001.frames'
    folder=Path(d)/'bin';folder.mkdir()
    orig=Path(d)/'mfbase.dll';orig.write_bytes(b'abcd')
    stale=folder/'mfreadwrite.dll'
    stale.write_bytes(b'keep')
    try: host.install(folder,orig)
    except FileExistsError: pass
    assert stale.read_bytes()==b'keep'
    stale.unlink()
    def encode(values):
        with p.open('w+b') as f:
            f.truncate(4096+1048576)
            with mmap.mmap(f.fileno(),0) as mm:
                struct.pack_into('<14I',mm,0,host.MAGIC,1,320,180,30,1,host.four('NV12'),320,1,48000,2,16,0,0)
                thread=threading.Thread(target=host.task,args=(mm,p,args,values))
                thread.start()
                def wait(x):
                    start=time.monotonic()
                    while host.peek(mm)!=x:
                        assert time.monotonic()-start<10
                        time.sleep(.002)
                wait(2)
                for i in range(30):
                    for aud,blob in [(0,(bytes([50])*160+bytes([190])*160)*180+bytes([64,200])*(320*180//4)),(1,bytes(1600*4))]:
                        struct.pack_into('<II',mm,48,len(blob),aud)
                        mm[4096:4096+len(blob)]=blob
                        host.put(mm,3);wait(2)
                host.put(mm,4);wait(5)
                thread.join()
                info=sp.check_output(['ffprobe','-v','error','-show_entries','stream=codec_name,nb_frames','-of','csv',str(p)+'.mp4'])
                count=15 if values else 30
                assert b'aac' in info and f'h264,{count}'.encode() in info,info
                data=sp.check_output(['ffmpeg','-loglevel','error','-i',str(p)+'.mp4','-frames:v','1','-pix_fmt','yuv420p','-f','rawvideo','-'])
                assert len(data)==320*180*3//2
                if values:
                    assert data[50]>data[270] and abs(data[320*180]-128)<5
                else:
                    assert data[50]<data[270] and data[320*180]<90
                Path(str(p)+'.mp4').unlink()
                print(info)
    encode(None)
    encode(dict(rate=200,wec_e=True,wec_sa=0,alignmentfliph=True))
