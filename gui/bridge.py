"""Temporary, exact-build integration. No vendor assets in this repository."""
from pathlib import Path
import hashlib,json,secrets,os,stat
import settings_sync as ss

ORIGINAL='2682b09461600afa568ab49fef78cca96bdbc09d45c435b69f57565917a1f0be'
SCRIPT='ui/dist/scripts/scripts.js'
LIMIT=8*1024*1024
MARK=b'/* WE Bridge.'
def digest(data):return hashlib.sha256(data).hexdigest()

def transform(original,session):
    if digest(original)!=ORIGINAL:raise ValueError('UI checksum mismatch')
    src=original.decode('utf-8')
    # Anchor each substitution to a single controller expression. Never patch
    # by guessing minified names after a Steam update.
    edits=[
      ('angular.merge(D.browserSettings,i.browser),','angular.merge(D.browserSettings,i.browser),WEBridgeProps.init(D,L),'),
      ('l,c,e=D.currentSelection.properties[D.selectedMonitor.location],d=[],p=new Map',
       'l,c,e=WEBridgeProps.restore(D,L,D.currentSelection.properties[D.selectedMonitor.location]),d=[],p=new Map'),
      # Snapshot editor state, then reconcile the typed response before WE
      # removes desktop controls. Keep the export submission untouched.
      ('"requestWallpaperProperties",e,u.location).then(function(e){return angular.isArray(e.properties)?',
       '"requestWallpaperProperties",e,u.location).then(function(e){if(u.isExporting)WEBridgeProps.stage(c,u.location,e,d.device.preset);return angular.isArray(e.properties)?'),
      ('function(){Oe(T).then(Re).then(function(e){0<e.length&&B.open("browseMobileUpload",',
       'function(){WEBridgeProps.prepare(D,L);Oe(T).then(Re).then(function(e){0<e.length&&B.open("browseMobileUpload",'),
    ]
    for var in ('e','i'):
        before='"applySingleProperty",angular.toJson('+var+')'
        edits.append((before,'"applySingleProperty",angular.toJson(WEBridgeProps.capture(D,'+var+'))'))
    for old,new in edits:
        if src.count(old)!=1:raise ValueError('Unknown UI layout')
        src=src.replace(old,new,1)
    prefix=Path(__file__).with_name('properties.js').read_text().replace('__WE_SESSION__',session)
    return (prefix+'\n'+src).encode()

class UiPatch:
    def __init__(self,root):
        self.root=root
        self.file=root/SCRIPT
        self.backup=root/'we-bridge/.ui-original'
        self.record=root/'we-bridge/.ui-state.json'
        self.session=None

    def check(self):
        for p in (self.root,self.root/'we-bridge',*list(self.file.parents)[:3],self.file,self.record,self.backup):
            if p.is_symlink():raise ss.SyncError('Symlink UI ditolak')
        st=self.file.stat()
        if st.st_uid!=os.getuid() or st.st_nlink!=1 or not stat.S_ISREG(st.st_mode):
            raise ss.SyncError('Pemilik atau jenis file UI tidak sesuai')
        return st.st_mode

    def restore(self):
        if not self.record.exists():return
        mode=self.check()
        data=ss.parse_json(ss.read_regular(self.record,1024))
        original=ss.read_regular(self.backup,LIMIT)
        if digest(original)!=ORIGINAL:raise ss.SyncError('Backup UI tidak cocok')
        current=ss.read_regular(self.file,LIMIT)
        if digest(current)!=ORIGINAL:
            if digest(current)!=data.get('patched') or not current.startswith(MARK):
                raise ss.SyncError('UI diubah aplikasi lain. File baru tidak ditimpa. Cek .ui-state.json.')
            ss.atomic_write(self.file,original,mode)
        self.record.unlink()
        self.backup.unlink()
        self.session=None

    def install(self):
        self.restore()
        if not self.file.is_file():return False
        mode=self.check()
        original=ss.read_regular(self.file,LIMIT)
        if digest(original)!=ORIGINAL:
            if original.startswith(MARK):raise ss.SyncError('Metadata pemulihan UI hilang')
            return False
        token=secrets.token_hex(16)
        updated=transform(original,token)
        if self.backup.exists() and ss.read_regular(self.backup,LIMIT)!=original:
            raise ss.SyncError('Cadangan UI lama tidak cocok')
        ss.atomic_write(self.backup,original)
        ss.atomic_write(self.record,json.dumps({'patched':digest(updated)}).encode())
        if ss.read_regular(self.file,LIMIT)!=original:raise ss.SyncError('UI berubah saat instalasi')
        ss.atomic_write(self.file,updated,mode)
        self.session=token
        return True
