"""DLL diagnostics survive polling boundaries, append, and truncation."""
import sys,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from decoder import complete_log_lines

with tempfile.TemporaryDirectory() as tmp:
    path=Path(tmp)/'we-video.log'
    rows=[f'000001c8 Reader {i:08x} position bytes 0000000100000000 tid 0000088c tick 0000000012345678'.encode()
          for i in range(80)]
    path.write_bytes(b'\r\n'.join(rows)+b'\r\n')
    seen=[]
    offset=0
    while offset<path.stat().st_size:
        chunk,next_offset=complete_log_lines(path,offset,budget=4096)
        assert next_offset>offset
        seen+=chunk
        offset=next_offset
    assert seen==rows
    partial=b'000001c8 Reader 000000ff restore hr '
    with path.open('ab') as out:out.write(partial)
    assert complete_log_lines(path,offset)==([],offset)
    with path.open('ab') as out:out.write(b'80004005\r\n')
    chunk,offset=complete_log_lines(path,offset)
    assert chunk==[partial+b'80004005']
    path.write_bytes(b'new session\n')
    assert complete_log_lines(path,offset)==([b'new session'],12)
    path.write_bytes(b'x'*5000+b'\nvalid record\n')
    assert complete_log_lines(path,0)[0]==[b'valid record']
    path.write_bytes(b'x'*5000)
    assert complete_log_lines(path,0)==([],0)
    with path.open('ab') as out:
        out.write(b'000001c8 Reader 00000001 result hr 00000000\nvalid next record\n')
    assert complete_log_lines(path,0)[0]==[b'valid next record']
print('Complete diagnostic records: chunk boundaries, partial append, truncation, overlong-line discard passed')
