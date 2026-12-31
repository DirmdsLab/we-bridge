"""Real asynchronous Preview startup, frame readiness and in-flight transfer regression.

The COM/D3D harness uses pthreads for CreateThread. FFmpeg is real; only its
first two output reads are delayed. The second read deliberately clears the
shared frame before waiting, so a successful transfer must use the last private
completed frame. Both scene (0x16) and ordinary-video (0x12) clients are active.
"""
import json
import os
from pathlib import Path
import subprocess as sp
import sys
import tempfile
import threading
import time
from types import SimpleNamespace

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
import decoder

decoder.TEST_PREVIEW = True
launches = []


class SlowPipe:
    def __init__(self, pipe):
        self.pipe = pipe
        self.reads = 0

    def readinto(self, target):
        self.reads += 1
        if self.reads == 1:
            time.sleep(0.5)
        elif self.reads == 2:
            target[:] = bytes(len(target))
            time.sleep(0.5)
        return self.pipe.readinto(target)

    def close(self):
        return self.pipe.close()


class SlowProcess:
    def __init__(self, *args, **kwargs):
        command = args[0]
        launches.append((str(command[command.index('-i') + 1]),
                         command[command.index('-pix_fmt') + 1]))
        self.process = sp.Popen(*args, **kwargs)
        self.stdout = SlowPipe(self.process.stdout)

    def __getattr__(self, name):
        return getattr(self.process, name)


# Keep the test's own compiler and encoder subprocesses unmodified.
decoder.sp = SimpleNamespace(check_output=sp.check_output, Popen=SlowProcess,
                             PIPE=sp.PIPE)

with tempfile.TemporaryDirectory() as directory:
    os.chdir(directory)
    sp.run(['gcc', '-mabi=ms', '-mno-red-zone', '-fshort-wchar', '-ffreestanding',
            '-fno-stack-protector', '-fpie', '-Os', '-c', root / 'video/engine.c',
            '-o', 'engine.o'], check=True)
    code = (root / 'video/mock.c').read_text()
    code = code.replace('#include <time.h>', '#include <time.h>\n#include <pthread.h>')
    code = code.replace('static char unipath[4096];',
                        'static _Thread_local char unipath[4096];')
    code = code.replace('static U maplen;', 'static U maplen;\nstatic volatile U *mapped;')
    code = code.replace('return mmap(NULL,maplen,PROT_READ|PROT_WRITE,MAP_SHARED,(intptr_t)h,0);',
                        'mapped=mmap(NULL,maplen,PROT_READ|PROT_WRITE,MAP_SHARED,(intptr_t)h,0);return (H)mapped;')
    begin = code.index('H abi CreateThread(')
    end = code.index('\nstatic FILE *src;', begin)
    code = code[:begin] + r'''
static U active_threads;
typedef struct { U(abi *start)(H); H arg; } ThreadStart;
static void *thread_start(void *arg){
 ThreadStart *job=arg;job->start(job->arg);free(job);
 __atomic_sub_fetch(&active_threads,1,__ATOMIC_RELEASE);return NULL;
}
H abi CreateThread(H a,Q b,U(abi *start)(H),H arg,U c,U*d){
 ThreadStart *job=malloc(sizeof(*job));assert(job);job->start=start;job->arg=arg;
 pthread_t thread;__atomic_add_fetch(&active_threads,1,__ATOMIC_RELEASE);
 assert(!pthread_create(&thread,NULL,thread_start,job));assert(!pthread_detach(thread));
 return (H)(intptr_t)dup(1);
}
''' + code[end:]
    code = code.replace('if(n==14)events++;',
                        'if(n==14)__atomic_add_fetch(&events,1,__ATOMIC_RELEASE);')
    begin = code.index('static int abi update(')
    end = code.index('\nstatic int abi ctx(', begin)
    code = code[:begin] + r'''
static int phase,cropped;
static int abi update(H o,H dst,U idx,H box,unsigned char*p,U pitch,U depth){
 assert(pitch==640*4);
 for(int y=0;y<384;y++)for(int x=0;x<640;x++){
   unsigned char *pixel=p+y*pitch+x*4;
   assert(pixel[3]==255);
   if(cropped&&(x<64||x>=576||y<24||y>=360)){
     assert(pixel[0]==0&&pixel[1]==0&&pixel[2]==0);continue;
   }
   int sy=cropped?(int)((0.25+(0.5*(y-24)/336))*96):y/4;
   int red=(sy<48)^phase;
   assert(pixel[1]<25);
   if(red)assert(pixel[rgba?0:2]>230&&pixel[rgba?2:0]<25);
   else assert(pixel[rgba?2:0]>230&&pixel[rgba?0:2]<25);
 }
 uploaded++;return 0;
}
''' + code[end:]
    code = code.replace('d[0]=160;d[1]=90;', 'd[0]=640;d[1]=384;')
    begin = code.index('int main(){')
    code = code[:begin] + r'''
static double now(void){
 struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return t.tv_sec+t.tv_nsec/1e9;
}
static double max_call;
static void bounded(double start){
 double elapsed=now()-start;if(elapsed>max_call)max_call=elapsed;
 assert(elapsed<0.2);
}
static void await_frame(Obj*e,Q*pts){
 double deadline=now()+5;
 while(1){double start=now();int hr=e->v[44](e,pts);bounded(start);
   if(!hr)return;assert(hr==1&&now()<deadline);usleep(1000);
 }
}
int main(){
 src=fopen("test.mp4","rb");assert(src);
 Obj *a=0,*b=0,*e=0,*layer[2];volatile U *jobs[2];
 Fn am[18]={[8]=(Fn)attr64,[17]=(Fn)attr};
 Fn sm[18]={[4]=(Fn)len,[6]=(Fn)position,[7]=(Fn)setposition,[9]=(Fn)readbytes,[15]=(Fn)currentposition};
 Fn tm[11]={[0]=(Fn)qi,[2]=(Fn)ok,[3]=(Fn)dev,[10]=(Fn)desc};
 Obj at={am},stream={sm},texture={tm};
 assert(!DllGetClassObject(&cls,&cf,&a));go(a,3,NULL,&fac,&b);
 for(int j=0;j<2;j++){
   go(b,3,j?18:22,&at,&e);double start=now();
   go(e,45,&stream,NULL);bounded(start);layer[j]=e;jobs[j]=mapped;
   Q pts=0;assert(e->v[14](e)==0);start=now();assert(e->v[44](e,&pts)==1);bounded(start);
 }
 assert(__atomic_load_n(&events,__ATOMIC_ACQUIRE)==0);
 double deadline=now()+5;
 while(__atomic_load_n(&events,__ATOMIC_ACQUIRE)!=2||
       __atomic_load_n(&active_threads,__ATOMIC_ACQUIRE)){
   assert(now()<deadline);usleep(1000);
 }
 for(int j=0;j<2;j++){
   e=layer[j];volatile U*m=jobs[j];U w,h;go(e,40,&w,&h);assert(w==160&&h==96);
   assert(e->v[14](e)==4&&m[9]==1&&m[8]==0);
   int(abi *seek)(H,double)=(void*)e->v[17];Q pts=0;double start;
   phase=0;rgba=1;cropped=0;
   start=now();assert(!e->v[44](e,&pts)&&pts==0);bounded(start);
   start=now();assert(!e->v[43](e,&texture,NULL,NULL,NULL));bounded(start);
   for(int color=0;color<4;color++){
     rgba=color&1;start=now();assert(!e->v[43](e,&texture,NULL,NULL,NULL));bounded(start);
     assert(m[8]==0&&m[1]==2);
   }
   assert(!seek(e,1.01/20));start=now();assert(e->v[44](e,&pts)==1);bounded(start);
   deadline=now()+3;
   while(m[1]!=3||m[4096/4]!=0){assert(now()<deadline);usleep(1000);}
   // The shared frame is now deliberately blank. It must never reach D3D.
   for(int color=0;color<4;color++){
     rgba=color&1;start=now();assert(!e->v[43](e,&texture,NULL,NULL,NULL));bounded(start);
     assert(m[8]==0);
   }
   await_frame(e,&pts);assert(pts==500000ULL);
   start=now();assert(!e->v[43](e,&texture,NULL,NULL,NULL));bounded(start);
   assert(!seek(e,20.01/20));await_frame(e,&pts);assert(pts==10000000ULL);
   phase=1;start=now();assert(!e->v[43](e,&texture,NULL,NULL,NULL));bounded(start);
   cropped=1;int rect[]={64,24,576,360};float crop[]={0,.25,1,.75};
   for(int color=0;color<2;color++){
     rgba=color;start=now();assert(!e->v[43](e,&texture,crop,rect,NULL));bounded(start);
   }
 }
 assert(uploaded==26);
 for(int j=0;j<2;j++){go(layer[j],42);go(layer[j],2);}
 go(b,2);go(a,2);fclose(src);
 printf("ASYNC_METRICS {\"clients\":2,\"uploads\":%u,\"max_render_or_source_ms\":%.3f}\n",uploaded,max_call*1000);
 return 0;
}
'''
    Path('async_mock.c').write_text(code)
    sp.run(['gcc', '-O1', '-fshort-wchar', '-pthread', 'async_mock.c',
            'engine.o', '-o', 'mock'], check=True)
    sp.run(['ffmpeg', '-nostdin', '-loglevel', 'error', '-f', 'lavfi', '-i',
            'color=red:s=160x96:r=20:d=1,drawbox=x=0:y=48:w=iw:h=48:color=blue:t=fill',
            '-f', 'lavfi', '-i',
            'color=blue:s=160x96:r=20:d=1,drawbox=x=0:y=48:w=iw:h=48:color=red:t=fill',
            '-filter_complex', '[0:v][1:v]concat=n=2:v=1:a=0',
            '-c:v', 'libx264', '-threads', '2', '-preset', 'ultrafast', '-crf', '18',
            'test.mp4'], check=True)
    stop = threading.Event()
    watcher = threading.Thread(target=decoder.watch, args=([Path.cwd()], stop), daemon=True)
    watcher.start()
    try:
        result = sp.run(['./mock'], timeout=20, check=True, text=True, capture_output=True)
    except sp.CalledProcessError as error:
        print(error.stdout, error.stderr, file=sys.stderr)
        raise
    finally:
        stop.set()
        watcher.join()
    metrics = next(line.removeprefix('ASYNC_METRICS ') for line in result.stdout.splitlines()
                   if line.startswith('ASYNC_METRICS '))
    assert json.loads(metrics)['uploads'] == 26
    assert len(launches) == 2, launches
    assert len({path for path, _ in launches}) == 2, launches
    assert all(fmt == 'bgra' for _, fmt in launches), launches
    assert not list(Path.cwd().glob('vt-*'))
    print('OK: async Preview 0x16 + 0x12, delayed decoder, first RGBA, format toggles,')
    print('    private cached frames during shared writes, crop/upscale/border, no format restarts')
    print('ASYNC_METRICS', metrics)
