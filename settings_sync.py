#!/usr/bin/env python3
"""Validated Wallpaper Engine property persistence, for automatic GUI events and optional JSON import.

The native GUI does not expose a supported event callback, so this tool NEVER
claims to record every slider automatically. After changing the native GUI, the GUI accessibility observer writes validated per-control deltas automatically when exposed by Wine/CEF; explicit `save` remains an optional fallback.

Saves overrides to a small durable shadow file, guards config writes with
per-file backups and atomically merges the overrides without touching video,
media or Steam binaries. The optional `watch` mode repairs WE config rewrites.
"""
from __future__ import annotations
import argparse
import contextlib
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
DEFAULT_ROOT = HERE.parent
STATE = HERE / '.settings.json'
LOCK = HERE / '.settings.lock'
MAX_INPUT = 128 * 1024
MAX_CONFIG = 16 * 1024 * 1024
MAX_PROJECT = 2 * 1024 * 1024
WORKSHOP_RE = re.compile(r'[A-Za-z]:(?:[/\\][^/\\:\x00]+)*[/\\]steamapps[/\\]workshop[/\\]content[/\\]431960[/\\]([0-9]{1,20})[/\\][^:\x00]+\.(?:pkg|mp4|webm|mkv|html?|json|mov|avi|gif)$', re.I)
KEY_RE = re.compile(r'(?!(?:__proto__|constructor|prototype)\Z)[\w. -]{1,128}\Z',re.I)
GLOBAL_KEYS = {'volume','playbackrate','playbackspeed','fps','speed', 'wec_e','wec_sa','wec_brs','wec_con','wec_hue','wcc_v','wcc_amt','wec_h','wec_b','wec_c','wec_r','wec_g','wec_v'}

class SyncError(ValueError):
    pass


def no_dup(pairs):
    d = {}
    for k,v in pairs:
        if k in d: raise SyncError('JSON memiliki key duplikat: '+str(k))
        d[k] = v
    return d


def reject_constant(value):
    raise SyncError('Nilai JSON non-finite tidak didukung: '+value)


def parse_json(b: bytes):
    if len(b) > MAX_CONFIG: raise SyncError('JSON terlalu besar')
    return json.loads(b.decode('utf-8-sig'), object_pairs_hook=no_dup, parse_constant=reject_constant)


def unpack_share(data):
    if not isinstance(data,dict) or not data: raise SyncError('Share JSON harus object non-kosong')
    if 'properties' in data and isinstance(data['properties'],dict) and len(data)==1:
        data = data['properties']
    elif 'wproperties' in data and isinstance(data['wproperties'],dict) and len(data)==1:
        data = data['wproperties']
    out={}
    for key,val in data.items():
        if not isinstance(key,str) or not KEY_RE.fullmatch(key): raise SyncError('Key properti tidak sah: '+repr(key))
        if isinstance(val,dict) and set(val)=={'value'}:
            val=val['value']
        if val is None or isinstance(val,(dict,list)) or not isinstance(val,(str,int,float,bool)):
            raise SyncError('Nilai properti bukan scalar: '+key)
        if isinstance(val,str) and (len(val)>8192 or '\x00' in val): raise SyncError('Nilai string tidak aman: '+key)
        out[key]=val
    if len(out)>256: raise SyncError('Terlalu banyak properti')
    return out


def read_regular(path: Path, cap=MAX_CONFIG) -> bytes:
    if path.is_symlink(): raise SyncError('Symlink ditolak: '+str(path))
    fd=os.open(path,os.O_RDONLY | os.O_NONBLOCK | getattr(os,'O_NOFOLLOW',0))
    try:
        st=os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_size>cap: raise SyncError('Bukan file normal atau file terlalu besar: '+str(path))
        out=b''
        while len(out)<=cap:
            chunk=os.read(fd, min(131072,cap+1-len(out)))
            if not chunk:break
            out+=chunk
        if len(out)>cap:raise SyncError('File terlalu besar')
        return out
    finally:os.close(fd)


def atomic_write(path: Path, data: bytes, original_mode=None):
    if path.is_symlink(): raise SyncError('Symlink ditolak: '+str(path))
    fd,tmp=tempfile.mkstemp(prefix='.we-bridge-',dir=path.parent)
    try:
        os.fchmod(fd, 0o600 if original_mode is None else (original_mode & 0o777))
        with os.fdopen(fd,'wb') as f:
            f.write(data);f.flush();os.fsync(f.fileno())
        os.replace(tmp,path)
        with contextlib.suppress(OSError):
            dfd=os.open(path.parent, os.O_DIRECTORY|os.O_RDONLY)
            try:os.fsync(dfd)
            finally:os.close(dfd)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)


def selected(config,monitor):
    try:
        path=config['steamuser']['general']['wallpaperconfig']['selectedwallpapers'][monitor]['file']
    except (KeyError,TypeError):raise SyncError('Monitor tidak tercatat dalam config.json: '+monitor)
    if not isinstance(path,str):raise SyncError('Path wallpaper pada monitor tidak valid')
    return path


def id_from_path(path):
    if not isinstance(path,str) or len(path)>4096 or any(x in ('.','..') for x in re.split(r'[/\\]',path)):return None
    m=WORKSHOP_RE.fullmatch(path)
    return m.group(1) if m else None


def project_path(root, wid):
    if not re.fullmatch(r'[0-9]{1,20}',wid):raise SyncError('Workshop ID tidak valid')
    if root.name!='wallpaper_engine' or root.parent.name!='common' or root.parent.parent.name!='steamapps':
        raise SyncError('Root wallpaper_engine tidak berada dalam steamapps/common yang dikenali')
    return root.parent.parent / 'workshop/content/431960' / wid / 'project.json'


def project_defs(root,wid):
    path=project_path(root,wid)
    if not path.is_file():raise SyncError('project.json tidak ditemukan: '+str(path))
    data=parse_json(read_regular(path,MAX_PROJECT))
    props=data.get('general',{}).get('properties',{})
    if not isinstance(props,dict):raise SyncError('Struktur properties tidak dikenal: '+str(path))
    # Wallpaper projects may expose a localization key as their MSAA label.
    loc=data.get('general',{}).get('localization',data.get('localization',{}))
    if isinstance(loc,dict):
        for spec in props.values():
            if not isinstance(spec,dict):continue
            title=spec.get('text')
            spec['_labels']=[table[title] for table in loc.values() if isinstance(table,dict)
                             and isinstance(title,str) and isinstance(table.get(title),str)]
    return props


def workshop_resource(root,wid):
    project=parse_json(read_regular(project_path(root,wid),MAX_PROJECT))
    typ=project.get('type')
    if str(typ).casefold()=='scene':filename='scene.pkg'
    else:
        filename=project.get('file')
        if not isinstance(filename,str) or not filename:
            raise SyncError('Nama file wallpaper tidak ditemukan dalam project.json')
        filename=filename.replace('\\','/')
        if filename.startswith('/') or any(part in ('','.','..') for part in filename.split('/')):
            raise SyncError('Path resource project.json tidak aman')
        if len(filename)>512 or any(ord(ch)<32 or ch in ':*?"<>|' for ch in filename):
            raise SyncError('Path resource tidak sesuai format aman')
    return f'S:/steamapps/workshop/content/431960/{wid}/{filename}'


def validate_value(key,value,spec):
    import math
    if not KEY_RE.fullmatch(key) or not isinstance(value,(str,int,float,bool)):raise SyncError('Invalid property')
    if type(value) is float and not math.isfinite(value):raise SyncError('Invalid number')
    if isinstance(value,str) and (len(value)>8192 or chr(0) in value):raise SyncError('Invalid string')
    if not isinstance(spec,dict):raise SyncError('Definisi property tidak valid: '+key)
    typ=spec.get('type')
    if typ=='bool' and not isinstance(value,bool):raise SyncError(key+' harus true atau false')
    if typ=='slider':
        if type(value) not in (float,int):raise SyncError(key+' harus angka')
        for bound,check in [('min',lambda v,b:v<b),('max',lambda v,b:v>b)]:
            b=spec.get(bound)
            if isinstance(b,(int,float)) and check(value,b):raise SyncError(f'{key} melewati {bound}={b}')
    if typ in ('color','text','file','directory','combo') and not isinstance(value,(str,int,float)):
        raise SyncError(key+' memerlukan string/nilai combo')
    if typ=='combo':
        choices=spec.get('options')
        if isinstance(choices,list) and choices:
            options={str(c.get('value')) for c in choices if isinstance(c,dict) and 'value' in c}
            if options and str(value) not in options:raise SyncError(key+' tidak sesuai opsi combo')
    return True


def match_target(root,config,props,monitor,workshop=None):
    original=selected(config,monitor)
    requested=str(workshop) if workshop is not None else None
    wid=id_from_path(original)
    ids=[]
    if requested:ids=[requested]
    elif wid:ids=[wid]
    if requested and not re.fullmatch(r'\d+',requested):raise SyncError('Workshop ID tidak valid')
    def fits(w):
        try:d=project_defs(root,w)
        except (SyncError,OSError):return None
        if not all(k in d or k in GLOBAL_KEYS for k in props):return None
        for k,v in props.items():
            if k in d:validate_value(k,v,d[k])
        return d
    if not requested and wid:
        d=fits(wid)
        if d is not None:return original,d
    if requested:
        d=fits(requested)
        if d is None:raise SyncError(f'Property tidak sesuai project.json Workshop {requested}')
        if requested==wid:return original,d
        # Preserve the actual image/resource extension as configured if this
        # is an already known config path. Otherwise use the project scene.pkg.
        for path in config.get('steamuser',{}).get('wproperties',{}):
            if id_from_path(path)==requested:return path,d
        return workshop_resource(root,requested),d
    workshop_root=root.parent.parent/'workshop/content/431960'
    candidates=[]
    if workshop_root.is_dir():
        for entry in os.scandir(workshop_root):
            if not entry.name.isdecimal() or not entry.is_dir(follow_symlinks=False): continue
            d=fits(entry.name)
            if d is not None:candidates.append((entry.name,d))
            if len(candidates)>15:break
    if len(candidates)==1:
        target,defs=candidates[0]
        return workshop_resource(root,target),defs
    if not candidates:raise SyncError('Tidak ditemukan wallpaper yang cocok. Gunakan --workshop ID setelah memilih wallpaper.')
    raise SyncError('JSON cocok dengan beberapa wallpaper ('+', '.join(w for w,_ in candidates[:8])+'). Gunakan --workshop ID.')


def lock_file(root):
    lock=root/'.settings.lock'
    if lock.is_symlink():raise SyncError('Symlink lock ditolak')
    f=os.fdopen(os.open(lock,os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW|os.O_NONBLOCK,0o600),'r+')
    fcntl.flock(f.fileno(),fcntl.LOCK_EX)
    return f


def merge(existing,shadow):
    if not isinstance(existing,dict) or not isinstance(existing.get('steamuser'),dict):
        raise SyncError('config.json tidak memiliki steamuser')
    store=existing['steamuser'].setdefault('wproperties',{})
    if not isinstance(store,dict):raise SyncError('wproperties bukan object')
    changed=0
    for path,monitors in shadow.items():
        if not isinstance(path,str) or not isinstance(monitors,dict):raise SyncError('State tidak sah')
        if path not in store:store[path]={}
        for monitor,props in monitors.items():
            if not re.fullmatch(r'Monitor\d+',monitor):raise SyncError('Monitor pada state tidak sah')
            if not isinstance(props,dict):raise SyncError('State properti tidak valid')
            dest=store[path].setdefault(monitor,{})
            if not isinstance(dest,dict):raise SyncError('Stored property bukan object')
            for k,v in props.items():
                if not KEY_RE.fullmatch(k) or isinstance(v,(dict,list)) or v is None:raise SyncError('State property tidak valid')
                if k not in dest or dest[k]!=v or type(dest[k])!=type(v):
                    dest[k]=v;changed+=1
    return changed


def state_path(root):return root/'we-bridge/.settings.json'

def read_shadow(root):
    path=state_path(root)
    if not path.exists():return {}
    data=parse_json(read_regular(path,MAX_CONFIG))
    if not isinstance(data,dict) or data.get('schema')!=1 or not isinstance(data.get('overrides'),dict):
        raise SyncError('State lokal rusak atau tidak dikenal')
    return data['overrides']


def snapshot_backup(config_file, before):
    # Keep backups separate from WE's own backup names.
    folder=config_file.parent/'config_backups'/'we-bridge'
    if folder.is_symlink() or folder.parent.is_symlink():raise SyncError('Unsafe backup directory')
    folder.mkdir(parents=True,exist_ok=True)
    dest=folder/(time.strftime('%Y%m%dT%H%M%SZ',time.gmtime())+'-'+hashlib.sha256(before).hexdigest()[:12]+'.json')
    if not dest.exists():
        fd=os.open(dest, os.O_WRONLY|os.O_CREAT|os.O_EXCL, 0o600)
        with os.fdopen(fd,'wb') as f:
            f.write(before);f.flush();os.fsync(f.fileno())
    # Limit disk usage during slider changes. Never touch WE's own backups.
    backups=sorted((p for p in folder.iterdir() if re.fullmatch(r'[0-9]{8}T[0-9]{6}Z-[0-9a-f]{12}\.json',p.name)
                    and not p.is_symlink()),key=lambda p:p.stat().st_mtime_ns)
    for old in backups[:-20]:
        if old!=dest:old.unlink(missing_ok=True)
    return dest


def apply(root, shadow, backup=True, removals=None):
    config_file=root/'config.json'
    for attempt in range(4):
        original=read_regular(config_file)
        new=parse_json(original)
        removed=0
        if removals:
            for path,monitor,previous,current in removals:
                dest=new['steamuser'].get('wproperties',{}).get(path,{}).get(monitor,{})
                if not isinstance(dest,dict):raise SyncError('Config tidak mempunyai property object yang valid')
                for key,old in previous.items():
                    if key not in current and key in dest and dest[key]==old and type(dest[key])==type(old):
                        del dest[key]
                        removed+=1
        changed=merge(new,shadow)+removed
        if not changed:return 0
        serialized=(json.dumps(new,ensure_ascii=False,indent='\t')+'\n').encode('utf-8')
        # If WE changed the file while parsing, retry rather than overwrite.
        if read_regular(config_file)!=original:
            time.sleep(.12);continue
        if backup:snapshot_backup(config_file,original)
        if read_regular(config_file)!=original:continue
        mode=config_file.stat().st_mode
        atomic_write(config_file,serialized,mode)
        return changed
    raise SyncError('config.json terus berubah; penyimpanan dibatalkan untuk menghindari konflik')


def save(root, props,monitor='Monitor0',workshop=None):
    if not re.fullmatch(r'Monitor\d+',monitor):raise SyncError('Monitor harus Monitor0, Monitor1, dst.')
    with lock_file(root):
        raw=read_regular(root/'config.json')
        data=parse_json(raw)
        path,_=match_target(root,data,props,monitor,workshop)
        shadow=read_shadow(root)
        previous=shadow.get(path,{}).get(monitor,{}).copy()
        shadow.setdefault(path,{})[monitor]=props.copy()
        # Share JSON is treated as a full snapshot for this wallpaper/monitor,
        # not as a stream of partial slider updates. This lets Reset stick.
        changed=apply(root,shadow,removals=[(path,monitor,previous,props)])
        state={'schema':1,'overrides':shadow}
        atomic_write(state_path(root),(json.dumps(state,ensure_ascii=False,indent=2)+'\n').encode('utf-8'))
        return path,changed


def migrate_from_v12(root):
    """Copy an existing v12 shadow once; preserve source unchanged for rollback."""
    target=state_path(root)
    prior=root/'we-video-v13/.settings-v13.json'
    if not prior.is_file():prior=root/'we-video-v12/.settings-v12.json'
    if target.exists() or not prior.is_file():return False
    with lock_file(root):
        if target.exists():return False
        data=parse_json(read_regular(prior,MAX_CONFIG))
        if not isinstance(data,dict) or data.get('schema')!=1 or not isinstance(data.get('overrides'),dict):
            raise SyncError('State versi sebelumnya tidak dikenal; migrasi dibatalkan')
        merge({'steamuser':{}},data['overrides'])
        atomic_write(target,(json.dumps(data,ensure_ascii=False,indent=2)+'\n').encode('utf-8'))
    return True


def save_delta(root, path, monitor, key, value, *, reset=False):
    """Persist exactly one validated GUI event, never other wallpaper properties.

    Caller must resolve the active project + label; this API never infers an
    unverified wallpaper target from an accessibility event.
    """
    if not isinstance(path,str) or not re.fullmatch(r'Monitor\d+',monitor):
        raise SyncError('Target monitor/proyek tidak valid')
    wid=id_from_path(path)
    if not wid:raise SyncError('Path workshop tidak dapat dipastikan')
    spec=project_defs(root,wid).get(key)
    if spec is None:raise SyncError('Properti tidak ada dalam project.json: '+key)
    if not reset:validate_value(key,value,spec)
    with lock_file(root):
        state=read_shadow(root)
        previous=state.get(path,{}).get(monitor,{}).copy()
        overrides=state.setdefault(path,{}).setdefault(monitor,{})
        if reset:overrides.pop(key,None)
        else:overrides[key]=value
        if not overrides:state[path].pop(monitor,None)
        if not state.get(path):state.pop(path,None)
        removals=[(path,monitor,previous,overrides)] if reset else None
        changed=apply(root,state,removals=removals)
        # State published only after a successful config update.
        atomic_write(state_path(root),(json.dumps({'schema':1,'overrides':state},ensure_ascii=False,indent=2)+'\n').encode('utf-8'))
        return changed


def persist(root, changes, native, *, repair=True):
    """Protect accepted controls against stale WE rewrites. Track changes to
    other native scalar settings as a second source, even without MSAA.
    A reset is an explicit default so a later stale value can't undo it."""
    with lock_file(root):
        shadow=read_shadow(root)
        keys=set(changes)
        dirty=False
        accepted_native=0
        for item,v in (*native.items(),*changes.items()):
            path,mon,key=item
            if not id_from_path(path) or not re.fullmatch(r'Monitor[0-9]+',mon):continue
            if not KEY_RE.fullmatch(key):continue
            bucket=shadow.setdefault(path,{}).setdefault(mon,{})
            if key not in bucket or bucket[key]!=v or type(bucket[key])!=type(v):
                bucket[key]=v
                dirty=True
                if item not in keys:accepted_native+=1
        if dirty:
            raw=json.dumps({'schema':1,'overrides':shadow},ensure_ascii=False,allow_nan=False,indent=2).encode()
            if len(raw)>MAX_CONFIG:raise SyncError('State terlalu besar')
            atomic_write(state_path(root),raw)
        return (apply(root,shadow) if repair and shadow else 0),accepted_native


def repair_once(root):
    with lock_file(root):
        shadow=read_shadow(root)
        return apply(root,shadow) if shadow else 0


def watch_in_host(root: Path, stop):
    """Low-cost repair of explicitly saved overrides; never watches clipboard."""
    last = None
    while not stop.wait(1.0):
        state = state_path(root)
        if not state.is_file():
            continue
        try:
            cfg = root/'config.json'
            st,ss = cfg.stat(),state.stat()
            key = (st.st_size,st.st_mtime_ns,st.st_ino,ss.st_size,ss.st_mtime_ns)
            if last==key:continue
            count=repair_once(root)
            st=cfg.stat()
            last = (st.st_size,st.st_mtime_ns,st.st_ino,ss.st_size,ss.st_mtime_ns)
            if count:print('WE Bridge settings sync: pemulihan',count,'nilai',flush=True)
        except (OSError,SyncError,ValueError) as error:
            print('WE Bridge settings sync:',error,flush=True)


def main(argv=None):
    ap=argparse.ArgumentParser(description='Persist Wallpaper Engine GUI Share JSON without modifying media components')
    ap.add_argument('action',choices=('save','watch','repair','status','forget'))
    ap.add_argument('--we',type=Path,default=DEFAULT_ROOT)
    ap.add_argument('--monitor',default='Monitor0')
    ap.add_argument('--workshop',help='Workshop ID bila wallpaper di preview tidak sama dengan pilihan tersimpan')
    ap.add_argument('--file',type=Path,help='Alternatif: JSON yang disalin dari GUI')
    ap.add_argument('--interval',type=float,default=1.0)
    ap.add_argument('--all',action='store_true',help='forget: hapus seluruh state sinkronisasi; bukan config.json')
    args=ap.parse_args(argv)
    root=args.we.expanduser().resolve(strict=True)
    if root.name!='wallpaper_engine':raise SyncError('--we harus direktori wallpaper_engine')
    if args.action=='save':
        if not args.file:raise SyncError('Pilih --file')
        raw=read_regular(args.file,MAX_INPUT)
        props=unpack_share(parse_json(raw))
        path,changed=save(root,props,args.monitor,args.workshop)
        print(f'Disimpan: {len(props)} properti, {changed} perubahan pada config.json')
        print('Wallpaper:',path,'Monitor:',args.monitor)
        print('Tersimpan secara permanen. Jika WE menimpa config saat keluar, host akan memulihkannya dari state.')
    elif args.action=='status':
        config=parse_json(read_regular(root/'config.json'))
        print('Pilihan monitor:',selected(config,args.monitor))
        shadow=read_shadow(root)
        print('Wallpaper terlindungi:',len(shadow),'Properti:',sum(len(p) for mons in shadow.values() for p in mons.values()))
    elif args.action=='repair':
        print('Diperbaiki:',repair_once(root),'nilai di config.json')
    elif args.action=='forget':
        if not args.all:raise SyncError('forget memerlukan --all untuk mencegah penghapusan tidak disengaja')
        with lock_file(root):
            p=state_path(root)
            if p.is_symlink():raise SyncError('Symlink state ditolak')
            p.unlink(missing_ok=True)
        print('State sinkronisasi telah dilepas; config.json tidak diubah.')
    else:
        if not (0.2 <= args.interval <= 60):raise SyncError('--interval harus 0.2 sampai 60 detik')
        print('Memantau penulisan config.json; tidak membaca clipboard atau mengamati interaksi GUI.',flush=True)
        last=None
        try:
            while True:
                cfg=root/'config.json'
                try:
                    st=cfg.stat();state=state_path(root)
                    sst=state.stat() if state.exists() else None
                    key=(st.st_size,st.st_mtime_ns,st.st_ino,
                         (sst.st_mtime_ns,sst.st_size) if sst else None)
                    if key!=last:
                        n=repair_once(root)
                        if n:print('Konfigurasi WE diselaraskan:',n,'nilai',flush=True)
                        st=cfg.stat()
                        last=(st.st_size,st.st_mtime_ns,st.st_ino,
                              (sst.st_mtime_ns,sst.st_size) if sst else None)
                except (OSError,SyncError) as e:
                    print('Peringatan sync:',e,flush=True)
                time.sleep(args.interval)
        except KeyboardInterrupt:
            return 0
    return 0

if __name__=='__main__':
    try:raise SystemExit(main())
    except (SyncError,ValueError,OSError) as e:raise SystemExit('ERROR '+str(e))
