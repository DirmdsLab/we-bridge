"""Legacy install API, safe staging, collisions, changed DLL refusal/removal."""
import json,sys,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import host
with tempfile.TemporaryDirectory() as t:
    root=Path(t)
    b=root/'bin'
    b.mkdir()
    orig=root/'original.dll'
    orig.write_bytes(b'BASE')
    for p in (root/'MFReadWrite.dll',b/'MFReadWrite.DLL',root/'we_mfbase.dll'):
        p.write_bytes(b'existing')
        try:host.install(b,orig)
        except FileExistsError:pass
        else:raise AssertionError('no refusal')
        assert p.read_bytes()==b'existing' and not (b/host.MARK).exists()
        p.unlink()
    for classic in (True,False):
        host.install(b,orig,classic)
        names=host.CLASSIC if classic else host.NAMES
        assert set(x for x in host.NAMES if (root/x).is_file())==names
        metadata=json.loads((b/host.MARK).read_text())
        assert set(metadata)==names and host.valid_manifest(metadata)
        assert not any((root/x).exists() for x in host.GUI_NAMES)
        p=b/'mfreadwrite.dll' if classic else root/'mfreadwrite.dll'
        prev=p.read_bytes()
        p.write_bytes(b'changed')
        try:host.remove(b)
        except RuntimeError:pass
        else:raise AssertionError('no refusal')
        assert all((root/x).is_file() for x in names)
        p.write_bytes(prev)
        host.remove(b)
        assert not any((root/x).exists() for x in host.NAMES)
        assert orig.read_bytes()==b'BASE'
print('OK refused collisions, refused removal after mutation, verified normal and builtin mode')
