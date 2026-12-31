"""Measure CPU scaling/upload preparation, without a GPU or decoder wait.

Optional comparison: python3 video/benchmark.py --baseline /path/to/we-video-v9
This is a mock-D3D CPU benchmark, not an end-to-end Wallpaper Engine FPS claim.
Both versions use the same current harness, real FFmpeg input and compiler flags.
"""
import argparse
import json
import os
from pathlib import Path
import statistics
import subprocess as sp
import sys
import tempfile
import threading

root = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--baseline', type=Path)
parser.add_argument('--iterations', type=int, default=120)
parser.add_argument('--samples', type=int, default=3)
args = parser.parse_args()
if not 1 <= args.iterations <= 10000 or not 1 <= args.samples <= 20:
    parser.error('iterations must be 1..10000 and samples 1..20')
sys.path.insert(0, str(root))
import decoder

decoder.TEST_PREVIEW = True
decoder.log = lambda *args: None
versions = [('current', root)]
if args.baseline:
    versions.insert(0, ('baseline', args.baseline.resolve()))

with tempfile.TemporaryDirectory() as directory:
    os.chdir(directory)
    sp.run(['ffmpeg', '-nostdin', '-loglevel', 'error', '-f', 'lavfi', '-i',
            'color=red:s=960x540:r=20:d=1', '-c:v', 'libx264', '-threads', '2',
            '-preset', 'ultrafast', 'test.mp4'], check=True)
    code = (root / 'video/mock.c').read_text()
    begin = code.index('static int abi update(')
    end = code.index('\nstatic int abi ctx(', begin)
    code = code[:begin] + r'''
static int abi update(H o,H dst,U idx,H box,unsigned char*p,U pitch,U depth){
 assert(pitch==3840*4);
 for(int y=0;y<2160;y+=359)for(int x=0;x<3840;x+=479){
   unsigned char *pixel=p+y*pitch+x*4;
   assert(pixel[0]<10&&pixel[1]<10&&pixel[2]>245&&pixel[3]==255);
 }
 uploaded++;return 0;
}
''' + code[end:]
    code = code.replace('d[0]=160;d[1]=90;', 'd[0]=3840;d[1]=2160;')
    begin = code.index('int main(){')
    code = code[:begin] + r'''
static double cpu(void){
 struct timespec t;clock_gettime(CLOCK_PROCESS_CPUTIME_ID,&t);return t.tv_sec+t.tv_nsec/1e9;
}
int main(int argc,char**argv){
 assert(argc==3);int iterations=atoi(argv[1]),samples=atoi(argv[2]);
 src=fopen("test.mp4","rb");assert(src);Obj *a=0,*b=0,*e=0;
 Fn am[18]={[8]=(Fn)attr64,[17]=(Fn)attr};
 Fn sm[18]={[4]=(Fn)len,[6]=(Fn)position,[7]=(Fn)setposition,[9]=(Fn)readbytes,[15]=(Fn)currentposition};
 Fn tm[11]={[0]=(Fn)qi,[2]=(Fn)ok,[3]=(Fn)dev,[10]=(Fn)desc};
 Obj at={am},stream={sm},texture={tm};
 assert(!DllGetClassObject(&cls,&cf,&a));go(a,3,NULL,&fac,&b);go(b,3,22,&at,&e);
 go(e,45,&stream,NULL);assert(events==1);U w,h;go(e,40,&w,&h);assert(w==960&&h==540);
 for(int i=0;i<8;i++)assert(!e->v[43](e,&texture,NULL,NULL,NULL));
 for(int sample=0;sample<samples;sample++){
   double start=cpu();
   for(int i=0;i<iterations;i++)assert(!e->v[43](e,&texture,NULL,NULL,NULL));
   printf("%.9f\n",(cpu()-start)*1000/iterations);
 }
 go(e,42);go(e,2);go(b,2);go(a,2);fclose(src);return 0;
}
'''
    Path('benchmark_mock.c').write_text(code)
    results = {}
    for name, source in versions:
        sp.run(['gcc', '-mabi=ms', '-mno-red-zone', '-fshort-wchar', '-ffreestanding',
                '-fno-stack-protector', '-fpie', '-Os', '-c', source / 'video/engine.c',
                '-o', 'engine.o'], check=True)
        sp.run(['gcc', '-O1', '-fshort-wchar', 'benchmark_mock.c', 'engine.o',
                '-o', 'mock'], check=True)
        stop = threading.Event()
        watcher = threading.Thread(target=decoder.watch, args=([Path.cwd()], stop), daemon=True)
        watcher.start()
        try:
            run = sp.run(['./mock', str(args.iterations), str(args.samples)], check=True,
                         text=True, capture_output=True, timeout=120)
        finally:
            stop.set()
            watcher.join()
        samples = [float(line) for line in run.stdout.splitlines()]
        assert len(samples) == args.samples
        assert not list(Path.cwd().glob('vt-*'))
        results[name] = {'cpu_ms_per_transfer': samples,
                         'median_cpu_ms': statistics.median(samples)}
    report = {'source': [960, 540], 'destination': [3840, 2160],
              'iterations_per_sample': args.iterations, 'samples': args.samples,
              'd3d': 'mock; sampled pixel verification', 'results': results}
    if 'baseline' in results:
        old = results['baseline']['median_cpu_ms']
        new = results['current']['median_cpu_ms']
        report['speedup'] = old / new
        report['cpu_reduction_percent'] = 100 * (1 - new / old)
    print(json.dumps(report, indent=2))
