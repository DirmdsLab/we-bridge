#!/usr/bin/env python3
"""Persist typed GUI edits and correlate single-item pre-render requests.
The accessibility observer is a fallback for unknown GUI builds.
"""
from __future__ import annotations
from collections import defaultdict
import json,os,stat,html,math
import re
import threading
from contextlib import contextmanager
import time
from pathlib import Path
import settings_sync as ss

INTERVAL=.045
DEBOUNCE=.12
MAX_EVENT_LINE=4096
MAX_LOG_FILE=8*1024*1024
# MSAA roles: listitem, checkbutton, radio, combo, slider, spin, text, editable.
LIST_ITEM=34
CHECK=44
RADIO=45
COMBO=46
SLIDER=51
SPIN=52
TEXT=42
EDIT=TEXT
VALUE_CHANGE=0x800e
STATE_CHANGE=0x800a
SELECTION=0x8006


def normalize(text):
    text=html.unescape(re.sub(r'<[^>]*>|\[/?(?:b|i|u|color|size)(?:=[^]]+)?\]','',text,flags=re.I))
    return ''.join(c for c in text.casefold() if c.isalnum())


def from_hex_utf16(value):
    if len(value)>3200 or len(value)%4 or not re.fullmatch('[0-9a-f]*',value):
        raise ValueError('Invalid UTF16 hex')
    return bytes.fromhex(value).decode('utf-16-be')


def parse_event(raw: bytes):
    if len(raw)>MAX_EVENT_LINE:raise ValueError('Event too large')
    text=raw.decode('ascii').rstrip('\r\n')
    parts=text.split('\t')
    if len(parts)!=5:raise ValueError('Invalid event record')
    event,role,state=(int(p,16) for p in parts[:3])
    if event not in (VALUE_CHANGE,STATE_CHANGE,SELECTION) or role not in (LIST_ITEM,CHECK,RADIO,COMBO,SLIDER,SPIN,TEXT,EDIT):
        raise ValueError('Unrecognized event type')
    return event,role,state,from_hex_utf16(parts[3]),from_hex_utf16(parts[4])


def convert_value(key, spec, event, role, state, raw):
    typ=spec.get('type')
    if state & 0x20000000:raise ValueError('Protected field')
    if typ=='bool' and state&0x20:raise ValueError('Indeterminate')
    if typ=='slider':
        raw=raw.strip().replace(',','.')
        if raw.endswith('%') and spec.get('max')==100:raw=raw[:-1].strip()
    if typ=='bool':
        if role in (CHECK,RADIO) and event in (STATE_CHANGE,VALUE_CHANGE,SELECTION):
            return bool(state & 0x10)
        if role in (TEXT,EDIT):
            if raw.casefold().strip() in ('on','checked','true','1'):return True
            if raw.casefold().strip() in ('off','unchecked','false','0'):return False
        raise ValueError('No boolean state in event')
    if typ=='slider' and role in (SLIDER,SPIN,EDIT,TEXT):
        if not re.fullmatch(r'[-+]?(?:\d+(?:\.\d*)?|\.\d+)',raw.strip()):
            raise ValueError('Slider value is not plain numeric')
        value=float(raw)
        if not -1e12<value<1e12:raise ValueError('Slider out of numeric range')
        return int(value) if value.is_integer() else value
    if typ=='combo' and role in (COMBO,RADIO,EDIT,TEXT):
        for choice in spec.get('options',[]):
            if isinstance(choice,dict) and (str(choice.get('value'))==raw or normalize(str(choice.get('label','')))==normalize(raw)):
                return choice['value']
        if not spec.get('options') and len(raw)<300:return raw
        raise ValueError('Unknown combo option')
    if typ=='color' and role in (EDIT,TEXT):
        value=raw.strip()
        if re.fullmatch(r'#[0-9a-fA-F]{6}',value):
            nums=[int(value[i:i+2],16)/255 for i in (1,3,5)]
            return ' '.join(format(x,'.7g') for x in nums)
        if re.fullmatch(r'(?:0(?:\.\d+)?|1(?:\.0+)?)(?:\s+(?:0(?:\.\d+)?|1(?:\.0+)?)){2}',value):return value
        raise ValueError('Unsupported color format')
    if typ in ('text','textinput','file','directory') and role in (TEXT,EDIT):return raw
    raise ValueError('Unsupported event type')


def key_by_label(defs):
    mapping=defaultdict(set)
    for key,spec in defs.items():
        if not isinstance(spec,dict):continue
        mapping[normalize(key)].add(key)
        title=spec.get('text')
        if isinstance(title,str):
            mapping[normalize(title)].add(key)
        for translation in spec.get('_labels',()):
            if isinstance(translation,str):mapping[normalize(translation)].add(key)
    return {k:next(iter(v)) for k,v in mapping.items() if k and len(v)==1}


class EventResolver:
    def __init__(self,root):
        self.root=Path(root)
        self.active_id=None
        self.selected_before=None
        self.project_cache={}
        self.title_index=None

    def specs(self,wid):
        if wid not in self.project_cache:
            self.project_cache[wid]=ss.project_defs(self.root,wid)
        return self.project_cache[wid]

    def index_titles(self):
        if self.title_index is not None:return self.title_index
        index=defaultdict(set)
        base=self.root.parent.parent/'workshop/content/431960'
        if base.is_dir():
            for ent in base.iterdir():
                if not ent.name.isdecimal() or ent.is_symlink() or not ent.is_dir():continue
                src=ent/'project.json'
                try:
                    d=ss.parse_json(ss.read_regular(src,ss.MAX_PROJECT))
                    title=d.get('title')
                    if isinstance(title,str) and title.strip():index[normalize(title)].add(ent.name)
                except (OSError,ValueError,ss.SyncError):pass
        self.title_index={k:next(iter(v)) for k,v in index.items() if k and len(v)==1}
        return self.title_index

    def selection(self,name):
        found=self.index_titles().get(normalize(name))
        self.active_id=found
        return found

    def target(self,defs_name,role,event,state,raw):
        cfg=ss.parse_json(ss.read_regular(self.root/'config.json'))
        selected=cfg.get('steamuser',{}).get('general',{}).get('wallpaperconfig',{}).get('selectedwallpapers',{})
        if not isinstance(selected,dict):return None
        signature=tuple((k,v.get("file")) for k,v in selected.items() if isinstance(v,dict))
        if self.selected_before and self.selected_before!=signature:self.active_id=None
        self.selected_before=signature
        matches=[]
        for monitor,entry in selected.items():
            if not isinstance(entry,dict) or not re.fullmatch('Monitor[0-9]+',monitor):continue
            path=entry.get('file')
            if not isinstance(path,str):continue
            wid=ss.id_from_path(path)
            # Prefer a unique GUI-selected wallpaper title, if provided by MSAA.
            if self.active_id and self.active_id!=wid:
                try:
                    preferred=[k for k in cfg['steamuser'].get('wproperties',{}) if ss.id_from_path(k)==self.active_id]
                    if len(preferred)>1:continue
                    if preferred:path=preferred[0]
                    else:
                        file=ss.workshop_resource(self.root,self.active_id).split('/')[-1]
                        if not wid:continue
                        path=re.sub(r'([/\\]431960[/\\])[0-9]+[/\\].+$',lambda m:m[1]+self.active_id+m[1][-1]+file,path)
                except (ss.SyncError,OSError,ValueError):continue
                wid=self.active_id
            if not wid:continue
            try:
                defs=dict(self.specs(wid))
                for k,v in cfg['steamuser'].get('wproperties',{}).get(path,{}).get(monitor,{}).items():
                    # Learn native names and types only where WE provided a value.
                    if k not in defs and k in ss.GLOBAL_KEYS:
                        if type(v) is bool:defs[k]={'type':'bool'}
                        elif type(v) in (float,int):defs[k]={'type':'slider'}
                
                key=key_by_label(defs).get(normalize(defs_name))
                if not key:continue
                value=convert_value(key,defs[key],event,role,state,raw)
                ss.validate_value(key,value,defs[key])
            except (ss.SyncError,OSError,ValueError,KeyError,TypeError):continue
            matches.append((path,monitor,key,value, value==defs[key].get('value') and type(value)==type(defs[key].get('value'))))
        # Never guess which display a change belongs to if multiple targets fit.
        return matches[0] if len(matches)==1 else None


class EventTail:
    def __init__(self,path):
        self.path=Path(path);self.file_id=None;self.offset=0;self.carry=b''
        try:
            st=self.path.lstat()
            self.file_id=(st.st_dev,st.st_ino);self.offset=st.st_size
        except OSError:pass

    def read(self):
        try:st=self.path.lstat()
        except OSError:return []
        if not stat.S_ISREG(st.st_mode) or st.st_nlink!=1:raise ValueError('Invalid GUI event file')
        id=(st.st_dev,st.st_ino)
        if st.st_size-self.offset>MAX_LOG_FILE:raise ValueError('GUI event log size limit exceeded')
        if id!=self.file_id or st.st_size<self.offset:
            self.file_id=id;self.offset=0;self.carry=b''
        if st.st_size==self.offset:return []
        with os.fdopen(os.open(self.path,os.O_NOFOLLOW|os.O_NONBLOCK|os.O_RDONLY),'rb') as f:
            current=os.fstat(f.fileno())
            if (current.st_dev,current.st_ino)!=id or current.st_uid!=os.getuid():raise ValueError('Event stream replaced')
            f.seek(self.offset);content=f.read(min(65536,st.st_size-self.offset))
            self.offset=f.tell()
        lines=(self.carry+content).split(b'\n')
        self.carry=lines.pop()
        if len(self.carry)>MAX_EVENT_LINE:self.carry=b''
        return [line+b'\n' for line in lines if line]


def native_values(config):
    """Only actual per-monitor scalar settings, never account/general fields."""
    result={}
    store=config.get('steamuser',{}).get('wproperties',{})
    if not isinstance(store,dict):raise ss.SyncError('Invalid wproperties')
    for path,mons in store.items():
        if not ss.id_from_path(path) or not isinstance(mons,dict):continue
        for mon,values in mons.items():
            if not re.fullmatch('Monitor[0-9]+',mon) or not isinstance(values,dict):continue
            for key,v in values.items():
                if not ss.KEY_RE.fullmatch(key):continue
                if not isinstance(v,(str,int,float,bool)):continue
                if type(v) is float and not math.isfinite(v):continue
                if isinstance(v,str) and (len(v)>8192 or '\x00' in v):continue
                result[path,mon,key]=v
    return result


def gui_values(config,session,metadata=None):
    """Read only this host's edits relayed by persistBrowserSettings."""
    if not session:return {},0
    entries={}
    rev=0
    # The browser group can live under different branches of WE config.
    def walk(obj,level):
        if not isinstance(obj,dict) or level>5:return
        for k,v in obj.items():
            if k=='webridgevalues' and isinstance(v,str):yield v
            elif k!='wproperties' and isinstance(v,dict):yield from walk(v,level+1)
    for s in walk(config,0):
        if len(s)>524288:continue
        try:data=ss.parse_json(s.encode())
        except (ValueError,UnicodeError):continue
        if not isinstance(data,dict) or data.get('session')!=session:continue
        if type(data.get('revision')) is not int or data['revision']<=rev:continue
        edits=data.get('edits')
        if not isinstance(edits,list) or len(edits)>2048:continue
        rev=data['revision']
        if metadata is not None:metadata['ticket']=data.get('ticket')
        entries={}
        for row in edits:
            if not isinstance(row,list) or len(row)!=3:continue
            path,mon,props=row
            if not ss.id_from_path(path) or not isinstance(mon,str) or not isinstance(props,dict):continue
            entries.update(native_values({'steamuser':{'wproperties':{path:{mon:props}}}}))
    return entries,rev


class Coordinator:
    """Single owner for GUI capture, native changes, writer and shutdown."""
    def __init__(self,root,logger=print,session=None):
        self.session=session
        self.last_revision=0
        self.gui_seen={}
        self.ticket=None
        self.consumed=0
        self.root=Path(root)
        self.folder=self.root/'we-bridge'
        self.folder.mkdir(exist_ok=True,mode=0o700)
        if self.folder.is_symlink():raise ss.SyncError('Folder bridge berupa symlink')
        self.cfg=self.root/'config.json'
        self.log=logger
        self.lock=threading.RLock()
        self.resolver=EventResolver(self.root)
        self.tail=EventTail(self.folder/'gui-events.log')
        self.queue=[]
        self.pending={}
        self.protected=set()
        self.counts=dict(gui_saved=0,event_count=0,accepted=0,unmatched=0,native_saved=0,repairs=0)
        self.last_status=None
        self.signature=None
        self.encoding=False
        self.previous={}
        self.ready=False
        if self.cfg.exists():
            if ss.migrate_from_v12(self.root):logger('Settings: migrasi salinan lama selesai.')
            # Restore before Steam can start. No delayed startup race.
            self.counts['repairs']+=ss.repair_once(self.root)
            self.previous=native_values(ss.parse_json(ss.read_regular(self.cfg)))
            # Preserve existing per-wallpaper values before WE can drop them.
            if self.previous:ss.persist(self.root,{},self.previous)
            self.ready=True
        self.counts.update(restored=len(self.previous),export_requests=0,scene_matched=0,scene_skipped=0)
        self.status()

    @contextmanager
    def during_encoding(self):
        # WE rewrites config during export. Keep new edits in the durable
        # shadow without repeatedly backing up/replacing the active config.
        with self.lock:self.encoding=True
        try:yield
        finally:
            with self.lock:
                self.encoding=False
                self.signature=None  # one reconciliation on the next poll

    def export_values(self):
        # Wait briefly for Angular/WE to commit its asynchronous browser
        # settings. Never reuse a previous or cancelled export across sessions.
        if not self.session:return None
        for retry in range(9):
            if not self.flush():raise ss.SyncError('Settings belum tersimpan')
            with self.lock:
                if self.ticket:
                    job=self.ticket
                    self.ticket=None
                    self.consumed=job['sequence']
                    if abs(time.time()-job['created']/1000)<=300:
                        return job['values']
                    return None
            if retry<8:time.sleep(.075)
        return None

    def receive_ticket(self,job,rev):
        self.ticket=None
        if not isinstance(job,dict):return
        seq=job.get('sequence')
        if type(seq) is not int or not self.consumed<seq<=rev:return
        if type(job.get('created')) is not int or not 0<job['created']<2**53:return
        if not ss.id_from_path(job.get('file')):return
        if not isinstance(job.get('location'),str) or not re.fullmatch(r'Monitor[0-9]+',job['location']):return
        if not isinstance(job.get('values'),dict):return
        for k in ('matched','skipped'):
            if type(job.get(k)) is not int or not 0<=job[k]<=65536:return
        self.ticket=job
        self.counts['export_requests']+=1
        self.counts['scene_matched']=job['matched']
        self.counts['scene_skipped']=job['skipped']

    def open_events(self):
        # The panel may only append to a host-created file. Reset between
        # hosts, keep the cursor across repeated Steam launches.
        p=self.tail.path
        fd=os.open(p,os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW|os.O_NONBLOCK,0o600)
        try:
            st=os.fstat(fd)
            if not stat.S_ISREG(st.st_mode) or st.st_nlink!=1 or st.st_uid!=os.getuid():
                raise ValueError("Invalid settings event file")
            os.fchmod(fd,0o600)
            os.ftruncate(fd,0)
            self.spool=(st.st_dev,st.st_ino)
            self.tail=EventTail(p)
        finally:os.close(fd)

    def close_events(self):
        try:
            st=self.tail.path.lstat()
            if getattr(self,'spool',None)==(st.st_dev,st.st_ino):
                self.tail.path.unlink()
        except FileNotFoundError:pass

    def status(self,error=False):
        c=self.counts
        label=('retry' if error else 'pending' if self.pending or self.queue else
               'saved' if c['accepted'] or c['native_saved'] else 'waiting')
        snapshot={**c,'mode':'direct' if self.session else 'msaa','gui_revision':self.last_revision,'pending':len(self.pending)+len(self.queue),'status':label}
        if self.last_status!=snapshot:
            ss.atomic_write(self.folder/'auto-status.json',json.dumps(snapshot,indent=2).encode())
            self.last_status=snapshot

    def flush(self,force=True):
        with self.lock:
            try:
                self._sync(force)
                self.status()
                return True
            except (OSError,ValueError,KeyError,TypeError,AttributeError) as ex:
                if (self.last_status or {}).get('status')!='retry':
                    self.log('Settings menunggu konfigurasi valid:',type(ex).__name__)
                try:self.status(True)
                except OSError:pass
                return False

    def _sync(self,force):
        for _ in range(0 if self.session else (128 if force else 1)):
            off=self.tail.offset
            self.queue.extend(self.tail.read())
            if self.tail.offset==off:break
        if not self.cfg.exists() and not self.ready and not self.queue:return
        st=self.cfg.stat()
        sig=(st.st_mtime_ns,st.st_size,st.st_ino)
        now=time.monotonic()
        if not force and not self.queue and not self.pending and sig==self.signature:return
        cfg=ss.parse_json(ss.read_regular(self.cfg))
        native=native_values(cfg)
        metadata={}
        edits,revision=gui_values(cfg,self.session,metadata)
        if revision>self.last_revision:
            self.receive_ticket(metadata.get("ticket"),revision)
            for k,v in edits.items():
                if k not in self.gui_seen or self.gui_seen[k]!=v or type(self.gui_seen[k])!=type(v):
                    self.pending[k]=(v,now)
                    self.counts['event_count']+=1
            self.gui_seen=edits
            self.last_revision=revision
        self.ready=True
        while self.queue:
            raw=self.queue[0]
            if raw.strip()==b'SESSION':
                self.resolver=EventResolver(self.root)
                self.queue.pop(0)
                continue
            try:
                event,role,state,name,value=parse_event(raw)
            except (ValueError,UnicodeError):
                self.counts['unmatched']+=1
                self.queue.pop(0)
                continue
            if event==SELECTION and role==LIST_ITEM:
                self.resolver.selection(name)
            else:
                target=self.resolver.target(name,role,event,state,value)
                if target is None:self.counts['unmatched']+=1
                else:
                    path,mon,key,v,_=target
                    delay=DEBOUNCE if role in (SLIDER,SPIN,TEXT,EDIT) else 0
                    self.pending[path,mon,key]=(v,now+delay)
            self.counts['event_count']+=1
            self.queue.pop(0)
        changes={k:v for k,(v,t) in self.pending.items() if force or now>=t}
        # A stale native write after close may contain an old value for a
        # captured control. Its latest observed GUI event takes precedence.
        updates={k:v for k,v in native.items() if k not in self.protected and k not in self.pending
                 and (k not in self.previous or v!=self.previous[k] or type(v)!=type(self.previous[k]))}
        if force or changes or sig!=self.signature:
            if self.encoding and not changes and not updates:
                n,count=0,0
            else:
                n,count=ss.persist(self.root,changes,updates,repair=not self.encoding)
            self.counts['native_saved']+=count
            if n and not changes:self.counts['repairs']+=n
            for k in changes:
                self.protected.add(k)
                del self.pending[k]
                self.counts['accepted']+=1
                if self.session:self.counts['gui_saved']+=1
                self.log('Settings tersimpan',ss.id_from_path(k[0]),k[1],k[2])
            if count:self.log('Settings tersimpan dari config WE',count)
            self.previous=native
            self.previous.update(changes)
            self.signature=sig

    def run(self,stop):
        while not stop.wait(INTERVAL):self.flush(False)
        self.flush()


def watch_in_host(root,stop,logger=print):
    Coordinator(root,logger).run(stop)
