import os,sys,tempfile,subprocess as sp,threading
from pathlib import Path
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import decoder
with tempfile.TemporaryDirectory() as d:
    os.chdir(d)
    sp.run(['gcc','-mabi=ms','-mno-red-zone','-fshort-wchar','-ffreestanding','-fno-stack-protector','-fpie','-Os','-c',root/'video/engine.c','-o','e.o'],check=True)
    sp.run(['gcc','-O1','-fshort-wchar',root/'video/mock.c','e.o','-o','mock'],check=True)
    sp.run(['ffmpeg','-nostdin','-loglevel','error','-f','lavfi','-i','color=red:s=160x90:r=30:d=1','-f','lavfi','-i','color=blue:s=160x90:r=30:d=1','-filter_complex','[0:v][1:v]concat=n=2:v=1:a=0','-c:v','libx264','test.mp4'],check=True)
    stop=threading.Event()
    t=threading.Thread(target=decoder.watch,args=([Path.cwd()],stop),daemon=True)
    t.start()
    try:sp.run(['./mock'],timeout=20,check=True)
    finally:
        stop.set()
        t.join()
        print(Path('we-video.log').read_text())
    assert not list(Path.cwd().glob('vt-*'))
