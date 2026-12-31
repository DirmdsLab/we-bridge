"""Local MP4 → BGRA or RGBA worker, independent of the export encoder."""
import sound
import os,sys,stat,struct,time,json,threading,subprocess as sp,mmap,re
from pathlib import Path
from fractions import Fraction
MAGIC=0x56544558
SIZE=4096+4096*4096*4
LOG=None
from contextlib import contextmanager
# Test harnesses can request the async path without a real Steam process.
TEST_PREVIEW=False
_profiles={}
_guard=threading.Lock()
_exports=0

@contextmanager
def exporting():
    """Promote live textures before acknowledging the sink writer."""
    global _exports
    with _guard:
        _exports+=1
        for m in _profiles.values():struct.pack_into('<I',m,76,0)
    try:
        log('EXPORT source resolution, writer controls output size/FPS')
        yield
    finally:
        with _guard:
            _exports-=1
            if not _exports:
                for m in _profiles.values():struct.pack_into('<I',m,76,1)
        log('EXPORT ended')

def is_preview(m,source):
    if not m[72] or LOG is None:return False
    # Only the panel's own renderer can get the proxy. Export subprocesses
    # and unknown PIDs start at source quality even before BeginWriting.
    session=LOG.parent/'session.log'
    for _ in range(12):
        try:
            with session.open('rb') as f:data=f.read(131072)
            match=re.search(rb'Tracking renderer PID = (\d+)',data)
            if match:return int(match[1])==int(source.name[3:11],16)
        except (OSError,ValueError):pass
        time.sleep(.08)
    return False

def log(*a):
    print('Video Texture |',*a,flush=True)
    if LOG is not None:
        try:
            with LOG.open('a',encoding='utf-8') as f:print('Video Texture |',*a,file=f)
        except OSError:pass
def put(m,n):struct.pack_into('<I',m,4,n)
def regular(p):
    s=p.lstat()
    return stat.S_ISREG(s.st_mode) and s.st_uid==os.getuid() and s.st_nlink==1
def complete_log_lines(path,offset,budget=16384):
    """Advance only through complete records, including a concurrently appended log.

    The DLL writes short records. Read to the end of the last line even when
    the byte budget ends inside it. An unfinished final line is retried on the
    next poll; an invalid overlong line is discarded rather than reassembled
    into a plausible diagnostic record.
    """
    rows=[]
    with path.open('rb') as f:
        f.seek(offset if offset<=os.fstat(f.fileno()).st_size else 0)
        first=offset=f.tell()
        while f.tell()-first<budget:
            row=f.readline(4097)
            if not row:break
            if len(row)>4096:
                while row and not row.endswith(b'\n'):
                    row=f.readline(4097)
                # Keep the record's start if even the overlong record has not
                # finished. Its future suffix must never become a new record.
                if not row:break
                offset=f.tell()
                continue
            if not row.endswith(b'\n'):break
            rows.append(row.rstrip(b'\r\n'))
            offset=f.tell()
    return rows,offset
def decode(m,source,stop,preview=False,restart=False):
    # Limit to local, self-contained media containers (no playlist or network protocols).
    with source.open('rb') as f: head=f.read(16)
    if head.startswith(b'\x1a\x45\xdf\xa3'):container='matroska'
    elif head[4:8] in (b'ftyp',b'moov',b'mdat',b'free',b'wide',b'skip'):container='mov'
    else:raise ValueError('Container tidak didukung (MP4/MOV atau Matroska/WebM)')
    opts=['-v','error','-protocol_whitelist','file','-f',container]
    meta=json.loads(sp.check_output(['ffprobe',*opts,'-show_entries',
        'stream=codec_type,codec_name,has_b_frames,width,height,avg_frame_rate,r_frame_rate,duration:format=duration','-of','json',str(source)],timeout=20))
    stream=next(s for s in meta['streams'] if s['codec_type']=='video')
    audio=any(s['codec_type']=='audio' for s in meta['streams'])
    flags=struct.unpack_from('<I',m,40)[0]
    struct.pack_into('<I',m,44,int(audio))
    log(source.stem,'AUDIO track',int(audio),'force mute',int(bool(flags&4)))
    w,h=stream['width'],stream['height']
    if not (0<w<=8192 and 0<h<=8192 and w*h<=4096*4096):raise ValueError('Ukuran tidak didukung')
    fps=Fraction(30)
    for key in ('avg_frame_rate','r_frame_rate'):
        try:rate=Fraction(stream[key])
        except (KeyError,ZeroDivisionError,ValueError):continue
        if 1<=rate<=120:fps=rate.limit_denominator(10000);break
    duration=float(stream.get('duration') or meta['format']['duration'])
    if not 0<duration<=86400:raise ValueError('Durasi tidak valid')
    filters=[]
    # Non-reference frames do not feed the decode of following frames.
    # Save CPU only for high-rate previews. Reopen without this option on export.
    skip=['-skip_frame','noref'] if (preview and fps>40 and stream.get('codec_name') in ('h264','hevc')
                                     and stream.get('has_b_frames',0)>0) else []
    if m[72]:struct.pack_into('<II',m,80,w,h)
    if preview:
        scale=min(1,960/max(w,h),540/min(w,h))
        tw,th=max(2,int(w*scale)//2*2),max(2,int(h*scale)//2*2)
        fps=min(fps,Fraction(20))
        log(source.stem,'source',w,h,'preview',tw,th,str(fps))
        if (tw,th)!=(w,h):filters.append(f'scale={tw}:{th}:flags=fast_bilinear')
        w,h=tw,th
    vf=','.join(['fps='+str(fps)]+filters+['tpad=stop_mode=clone:stop_duration=1'])
    struct.pack_into('<I',m,36,int(preview))
    struct.pack_into('<5I',m,8,w,h,fps.numerator,fps.denominator,max(1,round(duration*1000)))
    if restart:
        ms=struct.unpack_from('<I',m,88)[0]
        idx=min(int(ms*fps/1000),max(0,int(duration*fps)-1))
        struct.pack_into('<II',m,28,idx,0)
        if m[4] in (6,7):return
        put(m,1)
    log(source.stem,'profile','preview' if preview else 'source')
    log(source.stem,w,h,str(fps),'fps',duration,'s')
    proc=None
    current=-1
    pix=None
    n=w*h*4
    done=0
    discarded=None
    restarts=0
    since=time.monotonic()
    initial={}
    motion=False
    def counts():
        uploads,blits=struct.unpack_from('<II',m,64)
        return 'D3D11 '+str(uploads)+' HWND '+str(blits)
    def close():
        if proc:
            if proc.poll() is None:proc.kill()
            proc.wait()
            proc.stdout.close()
    finish=threading.Event()
    player=None
    if audio and not (flags&4):
        player=threading.Thread(target=sound.run,args=(m,source,opts,stop,finish,log),daemon=True)
        player.start()
    try:
        while not stop.is_set():
            state=m[4]
            if state==8:return True
            if state in (6,7):break
            if state not in (1,3):
                if not source.exists():break
                stop.wait(.002)
                continue
            idx,rgba=struct.unpack_from('<II',m,28)
            if idx>int(duration*float(fps))+2:raise ValueError('Frame di luar durasi')
            fmt='rgba' if rgba else 'bgra'
            if proc is None or fmt!=pix or idx<current or idx-current>24:
                close()
                pix=fmt
                restarts+=1
                seek=['-ss',str(float(idx/fps))] if idx else []
                proc=sp.Popen(['ffmpeg','-nostdin',*opts,*skip,'-threads','2','-noautorotate',*seek,'-i',str(source),
                     '-map','0:v:0','-an','-sn','-dn','-filter_threads','1','-vf',vf,
                     '-threads','1','-pix_fmt',fmt,'-f','rawvideo','pipe:1'],stdout=sp.PIPE)
                current=idx-1
            # Read the requested frame directly into the shared mapping.
            # Reuse a scratch buffer only for skipped frames.
            with memoryview(m)[4096:4096+n] as target:
                while current<idx:
                    if current+1==idx:
                        read=proc.stdout.readinto(target)
                    else:
                        if discarded is None:discarded=bytearray(n)
                        read=proc.stdout.readinto(discarded)
                    if read!=n:raise ValueError('Frame FFmpeg tidak lengkap')
                    current+=1
                if not motion:
                    sample=bytes(target[::max(1,(n//4096)|1)])
                    if pix not in initial:initial[pix]=(idx,sample)
                    elif idx!=initial[pix][0] and sample!=initial[pix][1]:
                        motion=True
                        log(source.stem,'FRAME CHANGE',initial[pix][0],idx,pix)
            if m[4] in (6,7):break
            put(m,2)
            done+=1
            if done in (1,10,30) or done%120==0:
                log(source.stem,'decoded',done,'index',idx,pix,'requests/s',round(done/max(.001,time.monotonic()-since),1),'starts',restarts,counts())
    finally:
        finish.set()
        log(source.stem,'ended',done,counts())
        close()
        if player:player.join()
def worker(p,stop):
    src=p.with_suffix('.src')
    try:
        with os.fdopen(os.open(p,os.O_RDWR|os.O_NOFOLLOW),'r+b') as f,mmap.mmap(f.fileno(),SIZE) as m:
            if struct.unpack_from('<II',m)!=(MAGIC,1):return
            try:
                if not regular(src):raise ValueError('Bukan file lokal')
                adaptive=is_preview(m,src)
                with _guard:
                    preview=TEST_PREVIEW or (adaptive and not _exports)
                    if adaptive:_profiles[p]=m
                    struct.pack_into('<II',m,72,int(adaptive),int(preview))
                try:
                    restart=False
                    while decode(m,src,stop,preview,restart):
                        if stop.is_set() or m[4]!=8:break
                        preview=bool(m[92])
                        restart=True
                finally:
                    with _guard:_profiles.pop(p,None)
            except Exception as ex:
                put(m,7)
                raise ex
    except Exception as ex:log(p.name,'ERROR',str(ex)[:220])
def watch(folders,stop):
    jobs={}
    started=time.time()-2
    offsets={p:p.stat().st_size for p in (f/'we-video.log' for f in folders) if p.is_file()}
    while not stop.is_set():
        for folder in folders:
            try:
                logpath=folder/'we-video.log'
                if logpath.is_file() and regular(logpath) and logpath.stat().st_mtime>=started:
                    rows,offsets[logpath]=complete_log_lines(logpath,offsets.get(logpath,0))
                    for line in rows:
                        if re.fullmatch(rb'[a-zA-Z0-9 _.,=-]+',line): log(folder.name,line.decode())
                for p in folder.glob('vt-*.job'):
                    if not re.fullmatch('vt-[a-f0-9]{24}[.]job',p.name):continue
                    if p in jobs or not regular(p) or p.stat().st_size!=SIZE:continue
                    if p.stat().st_mtime<started:continue
                    with p.open('rb') as f:
                        if f.read(8)!=struct.pack('<II',MAGIC,1):continue
                    t=threading.Thread(target=worker,args=(p,stop),daemon=True)
                    jobs[p]=t
                    t.start()
            except FileNotFoundError:pass
            except OSError as ex:log(ex)
        jobs={p:t for p,t in jobs.items() if t.is_alive() or p.exists()}
        stop.wait(.08)

    for t in jobs.values():t.join(.5)
