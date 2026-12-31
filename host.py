#!/usr/bin/env python3
"""WE Panel + Export. Host Linux untuk Wallpaper Engine 431960 dan FFmpeg."""
import threading,decoder,settings_sync,settings_auto
import fcntl
import argparse, contextlib, hashlib, json, mmap, os, re, shutil, signal, stat
import struct, subprocess as sp, sys, tempfile, time
from pathlib import Path
HERE=Path(__file__).resolve().parent
STEAM=Path.home()/'.var/app/com.valvesoftware.Steam/.local/share/Steam/steamapps'
MAGIC=0x57454d31
HDR=4096
def say(*args):
    print(*args,flush=True)

def peek(mm):
    return struct.unpack_from('<I',mm,4)[0]

def put(mm,x):
    struct.pack_into('<I',mm,4,x)

def four(s):
    return int.from_bytes(s.encode('ascii'),'little')

def save_video(movie,output,w,h):
    # Only open new files. mkstemp prevents collisions between jobs.
    output.mkdir(parents=True,exist_ok=True)
    stamp=time.strftime('WE_%Y-%m-%d_%H-%M-%S')
    fd,name=tempfile.mkstemp(prefix=f'{stamp}_{w}x{h}_',suffix='.mp4',dir=output)
    dest=Path(name)
    try:
        with os.fdopen(fd,'wb') as target, movie.open('rb') as source:
            # Let Btrfs and other supporting filesystems clone extents. A
            # separate inode keeps edits to the user's MP4 away from WE.
            if hasattr(os,'copy_file_range'):
                try:
                    while os.copy_file_range(source.fileno(),target.fileno(),8*1024**2):
                        pass
                except OSError:
                    pass  # Different filesystem. Continue at the current offsets.
            if source.tell()<movie.stat().st_size:
                shutil.copyfileobj(source,target,1024*1024)
        if dest.stat().st_size!=movie.stat().st_size: raise OSError('Salinan MP4 terpotong.')
    except BaseException:
        dest.unlink(missing_ok=True)
        raise
    return dest

def encoder_io(pid):
    try:
        fields=dict(line.split(': ') for line in Path(f'/proc/{pid}/io').read_text().splitlines())
        return int(fields['rchar']),int(fields['read_bytes'])
    except (OSError,KeyError,ValueError):
        return None

def desktop_filters(values):
    """Only numeric parameters generated here may enter the FFmpeg graph."""
    def number(key,default,low,high):
        value=values.get(key)
        return value if type(value) in (int,float) and low<=value<=high else default
    filters=[]
    if values.get("alignmentfliph") is True:filters.append('hflip')
    if values.get("wec_e") is True:
        # WE uses 50 as neutral. Approximate the shader in FFmpeg YUV.
        br=(number('wec_brs',50,0,100)/50)**2
        contrast=(number('wec_con',50,0,100)/50)**.5
        # WE's actual property is wec_sa (0..100, 50 neutral). v14
        # mistakenly read wec_sat and silently discarded exported saturation.
        sat=(number('wec_sa',50,0,100)/50)**.5
        hue=(number('wec_hue',50,0,100)-50)*3.6
        if (br,contrast,sat)!=(1,1,1):
            filters.append(f'eq=contrast={contrast:.6f}:brightness={min(1,(br-1)*.5):.6f}:saturation={sat:.6f}')
        if hue:filters.append(f'hue=h={hue:.6f}')
    return filters,number('rate',100,10,400)/100

def audio_tempo(rate):
    parts=[]
    while rate<.5:
        parts.append('atempo=0.5')
        rate*=2
    while rate>2:
        parts.append('atempo=2')
        rate/=2
    return ','.join(parts+[f'atempo={rate:.8f}'])

def task(mm,path,args,desktop=None):
    w,h,num,den,pix,pitch,pcm,sr,ch,bits=struct.unpack_from('<5Ii4I',mm,8)
    formats={21:('bgra',4),22:('bgra',4),20:('bgr24',3),four('NV12'):('nv12',0),
             four('IYUV'):('yuv420p',0),four('I420'):('yuv420p',0),
             four('YV12'):('yuv420p',0),four('YUY2'):('yuyv422',2),
             four('UYVY'):('uyvy422',2),four('RGBA'):('rgba',4),four('BGRA'):('bgra',4)}
    if not (0<w<=8192 and 0<h<=8192 and w%2==0 and h%2==0 and den and 0<num/den<=240):
        raise ValueError(f'Ukuran/FPS tidak didukung {w}x{h} {num}/{den}')
    if pix not in formats: raise ValueError(f'Format frame tidak didukung 0x{pix:08x}')
    fmt,bpp=formats[pix]
    flip=pitch<0 or (pitch==0 and pix in (20,21,22))
    if args.flip: flip=not flip
    if args.swap and fmt in ('bgra','rgba','bgr24'):
        fmt={'bgra':'rgba','rgba':'bgra','bgr24':'rgb24'}[fmt]
    say(f'Input {w}x{h} @ {num}/{den} fps, {fmt}, stride={pitch}, flip={flip}')
    sound={(1,8):'u8',(1,16):'s16le',(1,24):'s24le',(1,32):'s32le',(3,32):'f32le'}
    vfilt=['vflip'] if flip else []
    if pix==four('YV12'): vfilt.append('swapuv')
    extra,rate=desktop_filters(desktop or {})
    vfilt.extend(extra)
    if rate!=1:
        vfilt.extend(['settb=AVTB',f'setpts=(PTS-STARTPTS)/{rate:.8f}',
                      f'fps={num}/{den}:round=near'])
    decoder.log('EXPORT desktop',int(desktop is not None),'filters',len(extra),'rate_pct',round(rate*100,2))
    if desktop:
        # Bounded diagnostic for report.py: do not emit arbitrary color names
        # or untrusted user strings into a user's shared support report.
        def diag(key):
            v=desktop.get(key)
            return v if type(v) in (int,float) and 0<=v<=100 else -1
        decoder.log('EXPORT color enabled',int(desktop.get('wec_e') is True),
                    'brs',diag('wec_brs'),'con',diag('wec_con'),
                    'sa',diag('wec_sa'),'hue',diag('wec_hue'),
                    'scheme',int(isinstance(desktop.get('schemecolor'),str)),
                    'lut',int(bool(desktop.get('wcc_v') and desktop.get('wcc_amt'))))
        if desktop.get('wcc_v') and desktop.get('wcc_amt'):
            decoder.log('EXPORT color LUT present but not emulated')
    decoder.log('EXPORT encoder v11 handshake, no forced pacing or resource guard')
    base=['ffmpeg','-nostdin','-hide_banner','-loglevel','error','-n']
    final=Path(str(path)+'.mp4')
    if final.exists() or final.is_symlink(): raise FileExistsError(str(final))
    with tempfile.TemporaryDirectory(dir=path.parent,prefix='we-video-') as d:
        movie=Path(d)/'video.mp4'
        audio=Path(d)/'audio.pcm'
        mux=Path(d)/'mux.mp4'
        cmd=base+['-f','rawvideo','-pixel_format',fmt,'-video_size',f'{w}x{h}',
                 '-framerate',f'{num}/{den}','-i','pipe:0','-an']
        if vfilt: cmd+=['-vf',','.join(vfilt)]
        cmd+=['-c:v','libx264','-preset','veryfast','-crf','18','-pix_fmt','yuv420p','-movflags','+faststart',str(movie)]
        frames=0
        proc=sp.Popen(cmd,stdin=sp.PIPE)
        try:
            put(mm,2)
            start=time.monotonic()
            with audio.open('xb') as af:
                while True:
                    status=peek(mm)
                    if status==4: break
                    if status==6 or not path.exists(): raise RuntimeError('Wallpaper Engine membatalkan ekspor.')
                    if proc.poll() is not None: raise RuntimeError('FFmpeg berhenti sebelum Finalize.')
                    if status!=3:
                        if time.monotonic()-start>130: raise TimeoutError('Tidak ada frame baru selama 130 detik.')
                        time.sleep(.001)
                        continue
                    n,is_audio=struct.unpack_from('<II',mm,48)
                    if not 0<n<=len(mm)-HDR: raise ValueError(f'Ukuran sampel tidak valid {n}')
                    with memoryview(mm)[HDR:HDR+n] as view:
                        if is_audio:
                            if (pcm,bits) not in sound or not (1<=ch<=8 and 8000<=sr<=192000):
                                raise ValueError(f'Audio tidak didukung {pcm=} {bits=} {sr=} {ch=}')
                            af.write(view)
                        else:
                            row=w*bpp
                            needed=row*h if bpp else w*h*3//2
                            if needed==n: proc.stdin.write(view)
                            elif bpp and n%h==0 and row<n//h<=row+512:
                                step=n//h
                                for j in range(h): proc.stdin.write(view[j*step:j*step+row])
                            else: raise ValueError(f'Ukuran frame {n}, diharapkan {needed}, stride={pitch}')
                            frames+=1
                            if frames==1 or frames%100==0: say('Frame',frames)
                    if peek(mm)==6: raise RuntimeError('Ekspor dibatalkan.')
                    put(mm,2)
                    start=time.monotonic()
            io=encoder_io(proc.pid)
            if io:
                decoder.log('EXPORT FFmpeg before finalize',frames,'frames, rchar',io[0],
                            'read_bytes',io[1])
            proc.stdin.close()
            if proc.wait(timeout=100)!=0 or frames==0: raise RuntimeError('Gagal menyelesaikan H.264.')
            if audio.stat().st_size:
                sp.run(base+['-i',str(movie),'-f',sound[(pcm,bits)],'-ar',str(sr),'-ac',str(ch),'-i',str(audio),
                    '-map','0:v:0','-map','1:a:0',*(['-af',audio_tempo(rate)] if rate!=1 else []),'-c:v','copy','-c:a','aac','-b:a','192k','-movflags','+faststart',str(mux)],check=True,timeout=65)
                movie=mux
            count=frames
            if shutil.which('ffprobe'):
                stream=json.loads(sp.check_output(['ffprobe','-v','error','-select_streams','v:0','-show_entries',
                   'stream=codec_name,width,height,nb_frames','-of','json',str(movie)],timeout=10))['streams'][0]
                count=int(stream.get('nb_frames',frames))
                if ((stream['codec_name'],stream['width'],stream['height'])!=('h264',w,h)
                        or count<=0 or (rate==1 and count!=frames)
                        or (rate!=1 and abs(count-frames/rate)>max(3,2/rate))):
                    raise ValueError(f'Hasil ffprobe tidak sesuai {stream}')
            if peek(mm)!=4: raise RuntimeError('Permintaan Finalize sudah ditutup.')
            # Publish only a complete file and never replace an existing file.
            try: os.link(movie,final)
            except FileExistsError: raise
            except OSError:
                with movie.open('rb') as src,final.open('xb') as dst: shutil.copyfileobj(src,dst)
            say(f'MP4 siap, {count} frame. Menunggu Wallpaper Engine mengemas .mpkg.')
            put(mm,5)
            # The private FFmpeg file remains available until this context
            # closes, even after the DLL has deleted the handoff file.
            output=getattr(args,'output',None)
            if output is not None:
                try:
                    say('Salinan MP4:',save_video(movie,output,w,h))
                except OSError as exc:
                    say('Peringatan: salinan MP4 gagal, proses .mpkg tetap berjalan.',str(exc))
        finally:
            if proc.poll() is None: proc.kill();proc.wait()
            with contextlib.suppress(BrokenPipeError): proc.stdin.close()

def serve(folder,args):
    log=folder/'we-export.log'
    off=log.stat().st_size if log.is_file() else 0
    while True:
        if log.is_file() and not log.is_symlink():
            with log.open('rb') as f:
                if os.fstat(f.fileno()).st_size<off: off=0
                f.seek(off)
                lines=f.read(8192)
                off=f.tell()
                for line in lines.splitlines(): say('DLL',re.sub(rb'[^ -~]',b'?',line).decode('ascii'))
        for path in folder.glob('we-*.frames'):
            if path.name in getattr(args,'old_frames',()):continue
            if not re.fullmatch(r'we-[0-9a-f]{24}\.frames',path.name): continue
            try:
                with os.fdopen(os.open(path,os.O_RDWR|os.O_NOFOLLOW|os.O_NONBLOCK),'r+b') as f:
                    info=os.fstat(f.fileno())
                    if not (stat.S_ISREG(info.st_mode) and info.st_uid==os.getuid() and info.st_nlink==1
                            and HDR<info.st_size<=HDR+160*1024**2): continue
                    with mmap.mmap(f.fileno(),0) as mm:
                        if struct.unpack_from('<II',mm)!=(MAGIC,1):continue
                        try:
                            # Keep the proven v11 sink-writer handshake.  The
                            # GUI snapshot is independent from the encoder:
                            # never kill FFmpeg for transient global PSI or
                            # swap readings (previously caused stage 3/1).
                            with decoder.exporting():
                                if hasattr(args,'settings') and not args.settings.session and not args.settings.flush():
                                    raise RuntimeError('Settings belum tersimpan. Ekspor dibatalkan.')
                                desktop=args.settings.export_values() if hasattr(args,'settings') else None
                                if desktop is None:
                                    say('Tidak ada snapshot GUI ekspor. Menggunakan properti bawaan WE.')
                                sync=args.settings.during_encoding() if hasattr(args,'settings') else contextlib.nullcontext()
                                with sync:task(mm,path,args,desktop)
                        except BaseException as e:
                            put(mm,7)
                            if not isinstance(e,Exception): raise
                            decoder.log('EXPORT ERROR',type(e).__name__,str(e))
                            say('ERROR',str(e))
            except FileNotFoundError: pass
        time.sleep(.12)

def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

MARK='.we-video-v1.json'
CLASSIC={'bin/we_mfbase.dll','bin/mfreadwrite.dll','bin/mfmediaengine.dll','mfmediaengine.dll'}

NAMES=CLASSIC|{'mfreadwrite.dll','we_mfbase.dll'}
GUI_NAMES={'bin/userenv.dll','bin/we_userenv_orig.dll'}
LAYOUTS=(CLASSIC,NAMES,CLASSIC|GUI_NAMES,NAMES|GUI_NAMES)

def gui_source(prefix,original):
    """Prefer this prefix; otherwise use the selected base DLL's runtime."""
    candidates=(prefix/'drive_c/windows/system32/userenv.dll',original.with_name('userenv.dll'))
    return next((path for path in candidates if path.is_file()),None)

def valid_manifest(files):
    return (isinstance(files,dict) and set(files) in LAYOUTS
            and all(isinstance(value,str) and re.fullmatch('[0-9a-f]{64}',value)
                    for value in files.values()))

def checked_manifest(folder):
    root=folder.parent
    marker=folder/MARK
    if root.is_symlink() or folder.is_symlink() or marker.is_symlink():
        raise ValueError('Lokasi atau metadata DLL berupa symlink.')
    if not marker.exists():return None
    st=marker.lstat()
    if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.geteuid() or st.st_nlink!=1:
        raise ValueError('Metadata DLL bukan file milik pengguna yang valid.')
    files=settings_sync.parse_json(settings_sync.read_regular(marker,4096))
    if not valid_manifest(files): raise ValueError('Metadata tidak sesuai.')
    for name,expected in files.items():
        path=root/name
        try:info=path.lstat()
        except FileNotFoundError:continue  # interrupted setup or removal
        if (not stat.S_ISREG(info.st_mode) or info.st_nlink!=1 or info.st_uid!=os.geteuid()
            or info.st_size>64*1024**2 or digest(path)!=expected):
            raise RuntimeError(f'File berubah, tidak dihapus: {path}')
    return files

def running_we(proc=Path('/proc')):
    # A directory flock catches a live host. A surviving Wine client can
    # outlive that host, so also check known WE process names before recovery.
    names={'wallpaper32.exe','wallpaper64.exe','wallpaperui.exe','panelhost.exe'}
    for entry in proc.iterdir():
        if not entry.name.isdecimal():continue
        try:
            if entry.stat().st_uid!=os.geteuid():continue
            name=(entry/'comm').read_bytes().strip().lower().decode('ascii','ignore')
            if name in names:return name
            if name.startswith('wine'):
                with (entry/'cmdline').open('rb') as f:args=f.read(8192).split(b'\0')[:2]
                for arg in args:
                    exe=arg.replace(b'\\',b'/').rsplit(b'/',1)[-1].decode('utf8','replace').lower()
                    if exe in names:return exe
        except (FileNotFoundError,ProcessLookupError,PermissionError):continue
    return None

def remove(folder):
    files=checked_manifest(folder)
    if files is None:return
    for name in files:(folder.parent/name).unlink(missing_ok=True)
    (folder/MARK).unlink()

def recover(folder,ui):
    # Called only under the installation's exclusive lock. Validate all
    # hashes first, then let UiPatch validate its own record and backup.
    files=checked_manifest(folder)
    if ui.record.is_symlink():raise ValueError('Metadata UI berupa symlink.')
    if files is None and not ui.record.exists():return False
    active=running_we()
    if active:raise RuntimeError(f'{active} masih aktif. Tutup WE sepenuhnya di Steam sebelum pemulihan.')
    ui.restore()
    if files is not None:remove(folder)
    say('Sesi lama dipulihkan. Hanya file sementara yang terverifikasi dilepas.')
    return True

def install(folder,original,builtin=False,gui_original=None):
    root=folder.parent
    marker=folder/MARK
    files={'bin/we_mfbase.dll':original,'bin/mfreadwrite.dll':HERE/'mfreadwrite.dll',
           'bin/mfmediaengine.dll':HERE/'video/mfmediaengine.dll','mfmediaengine.dll':HERE/'video/mfmediaengine.dll'}
    if not builtin:
        files.update({'mfreadwrite.dll':HERE/'reader/mfreadwrite.dll','we_mfbase.dll':original})
    gui_state=None
    if gui_original is not None:
        from gui.prepare import prepare_bytes
        gui_bytes=gui_original.read_bytes()
        proxy=prepare_bytes(gui_bytes)
        if proxy is None:
            gui_state='API DeriveAppContainerSidFromAppContainerName sudah tersedia; DLL GUI bawaan dipakai.'
        else:
            files.update({'bin/userenv.dll':proxy,'bin/we_userenv_orig.dll':gui_bytes})
            gui_state=f'aktif untuk wallpaperui.exe; DLL dasar {gui_original}'
    for parent in (root,folder):
        reserved={(root/name).name for name in NAMES|set(files) if (root/name).parent==parent}
        if parent==folder:reserved.update([MARK,'.we-export-v1.json'])
        for item in parent.iterdir():
            if item.name.lower() in reserved:raise FileExistsError(f'Konflik file tanpa bukti kepemilikan WE Bridge: {item}. File dibiarkan utuh.')
    hashes={name:hashlib.sha256(src).hexdigest() if isinstance(src,bytes) else digest(src)
            for name,src in files.items()}
    staged=[]
    marked=False
    try:
        with marker.open('x') as f:
            marked=True
            json.dump(hashes,f)
            f.flush()
            os.fsync(f.fileno())
        # Make the recovery record durable before staging any DLL.
        directory=os.open(folder,os.O_DIRECTORY|os.O_RDONLY)
        try:os.fsync(directory)
        finally:os.close(directory)
        for name,src in files.items():
            dst=root/name
            with dst.open('xb') as w:
                staged.append(dst)
                if isinstance(src,bytes):w.write(src)
                else:
                    with src.open('rb') as r:shutil.copyfileobj(r,w)
            if digest(dst)!=hashes[name]:raise OSError('Salinan tidak lengkap.')
    except BaseException:
        for path in staged:path.unlink(missing_ok=True)
        if marked:marker.unlink(missing_ok=True)
        raise
    if gui_state is not None:say('GUI bridge:',gui_state)

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    local=HERE.parent
    default=local.parent.parent if local.name=='wallpaper_engine' and local.parent.name=='common' else STEAM
    ap.add_argument('--steamapps',type=Path,default=default)
    output=ap.add_mutually_exclusive_group()
    output.add_argument('--output',type=Path,default=Path.home()/'Videos/WE-Exports',help='Folder salinan MP4')
    output.add_argument('--no-copy',action='store_true',help='Hanya serahkan video kepada Wallpaper Engine')
    ap.add_argument('--prefix',type=Path,help='Path menuju folder pfx untuk 431960')
    ap.add_argument('--remove',action='store_true')
    ap.add_argument('--flip',action='store_true',help='Balik vertikal relatif terhadap deteksi otomatis')
    ap.add_argument('--swap',action='store_true',help='Tukar kanal merah dan biru pada RGB')
    ap.add_argument('--builtin-reader',action='store_true',help='Kontrol pembanding memakai reader bawaan Proton di renderer.')
    ap.add_argument('--no-gui-fix',action='store_true',help='Nonaktifkan bridge API userenv untuk GUI; tidak mengubah prefix Proton.')
    args=ap.parse_args()
    os.umask(0o077)
    if os.geteuid()==0: raise RuntimeError('Jalankan tanpa sudo.')
    folder=args.steamapps/'common/wallpaper_engine/bin'
    if not (folder/'wallpaperui.exe').is_file() and not args.remove:
        raise FileNotFoundError(f'wallpaperui.exe tidak ada di {folder}. Gunakan --steamapps /lokasi/steamapps')
    # An exclusive directory lock also protects recovery from --remove while
    # another host is serving the same installation.
    host_lock=os.open(folder.parent,os.O_DIRECTORY|os.O_RDONLY)
    try:fcntl.flock(host_lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    except BlockingIOError:raise RuntimeError('Host lain sudah aktif untuk instalasi ini.')
    from gui.bridge import UiPatch
    ui=UiPatch(folder.parent)
    if args.remove:
        if not recover(folder,ui):say('Tidak ada penanda sesi yang dapat dipulihkan. DLL lain dibiarkan utuh.')
        return
    args.output=None if args.no_copy else args.output.expanduser().absolute()
    prefix=args.prefix or args.steamapps/'compatdata/431960/pfx' 
    original=prefix/'drive_c/windows/system32/mfreadwrite.dll'
    if not original.is_file() and not args.prefix:
        flat=Path.home()/'.var/app/com.valvesoftware.Steam'
        roots=[args.steamapps.parent]
        if flat in args.steamapps.resolve().parents:roots.extend([flat/'data/Steam',flat/'.local/share/Steam'])
        else:roots.extend([Path.home()/'.local/share/Steam',Path.home()/'.steam/root'])
        candidates=(root/'compatibilitytools.d'/ge/'files'/lib/'wine/x86_64-windows/mfreadwrite.dll'
                    for root in roots for ge in ('GE-Proton11-20-x86_64','GE-Proton11-20')
                    for lib in ('lib','lib64'))
        original=next((f for f in candidates if f.is_file()),original)
    if not original.is_file():
        raise FileNotFoundError(f'Periksa lokasi prefix dengan --prefix. Tidak ada {original}')
    raw=original.read_bytes()
    if raw[:2]!=b'MZ' or raw[int.from_bytes(raw[60:64],'little')+4:][:2]!=b'\x64\x86':
        raise ValueError('mfreadwrite.dll prefix bukan PE x64.')
    say('DLL dasar Proton:',original)
    gui_original=None if args.no_gui_fix else gui_source(prefix,original)
    if args.no_gui_fix:
        say('GUI bridge: nonaktif (--no-gui-fix).')
    elif gui_original is None:
        say('GUI bridge: tidak dipasang; userenv.dll tidak ditemukan pada prefix/runtime yang dipilih.')
    if b'libx264 ' not in sp.check_output(['ffmpeg','-hide_banner','-encoders']):
        raise ValueError('FFmpeg harus punya encoder libx264.')
    signal.signal(signal.SIGTERM,signal.default_int_handler)
    signal.signal(signal.SIGHUP,signal.default_int_handler)
    if not shutil.which('ffprobe'):raise RuntimeError('Pasang ffprobe dari FFmpeg.')
    say('Audio preview:',decoder.sound.PLAYER or 'Pasang mpv atau ffplay untuk suara.')
    decoder.LOG=HERE/'decoder.log'
    stop=threading.Event()
    monitor=threading.Thread(target=decoder.watch,args=([folder.parent,folder,HERE/'video'],stop),daemon=True)
    recover(folder,ui)
    # An abandoned stage-1 mapping can otherwise look like a new writer.
    args.old_frames={path.name for path in folder.glob('we-*.frames')}
    install(folder,original,args.builtin_reader,gui_original=gui_original)
    try:
        decoder.LOG.write_text('WE Bridge v15 decoder session\n')
        direct=ui.install()
        args.settings=settings_auto.Coordinator(folder.parent,say,ui.session)
        if direct:
            say('GUI direct terpasang. Auto-save dan snapshot ekspor aktif.')
            # The native GUI data is authoritative. Never mix it with MSAA.
            stale=args.settings.tail.path
            if stale.exists():
                args.settings.open_events()
                args.settings.close_events()
        else:
            args.settings.open_events()
            say('Build UI belum dikenali. Fallback MSAA, periksa accepted setelah mengubah setting.')
        autowatcher=threading.Thread(target=args.settings.run,args=(stop,),daemon=True)
        autowatcher.start()
        monitor.start()
        decoder.log('Profil otomatis. Preview 960×540 maks 20 fps, ekspor mengikuti preset WE.')
        say('Pembaca renderer:', 'bawaan Proton' if args.builtin_reader else 'salinan sementara untuk pembacaan lokal')
        say('Siap. Jalankan Wallpaper Engine dari Steam. Biarkan terminal terbuka.')
        say('Launch Options  bash ./we-bridge/launch.sh %command%  (CEF sandbox tidak dinonaktifkan)')
        if args.output is not None:say('Folder salinan MP4:',args.output)
        say('Auto settings aktif. Periksa pesan Settings tersimpan saat mengubah kontrol GUI.')
        say('Pantau status we-bridge/auto-status.json. Periksa gui_saved, accepted dan native_saved.')
        say('Ekspor memakai jalur H.264 v11; sinkronisasi settings GUI tetap aktif.')
        say('Klik kanan scene aktif dan pilih Export .mpkg > High Performance.')
        say('Setelah selesai, tutup Wallpaper Engine lalu tekan Ctrl+C di sini.')
        serve(folder,args)
    finally:
        stop.set()
        if monitor.is_alive():monitor.join(2)
        if 'autowatcher' in locals() and autowatcher.is_alive():autowatcher.join(2)
        if hasattr(args,'settings') and not args.settings.flush():say('Peringatan: periksa auto-status.json sebelum membuka ulang.')
        try:
            settings_sync.repair_once(folder.parent)
        except (ValueError,OSError) as error:
            say('Peringatan: sinkronisasi akhir konfigurasi:',error)
        if hasattr(args,'settings'):
            with contextlib.suppress(OSError):args.settings.close_events()
        try:ui.restore()
        finally:remove(folder)

if __name__=='__main__':
    try: main()
    except KeyboardInterrupt: pass
    except Exception as e: sys.exit('ERROR '+str(e))
