"""Verify caller-preserving cursor recovery and reject partial/unstable copies."""
import os
from pathlib import Path
import subprocess as sp
import tempfile

root=Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory() as d:
    os.chdir(d)
    sp.run(['gcc','-mabi=ms','-mno-red-zone','-fshort-wchar','-ffreestanding',
            '-fno-stack-protector','-fpie','-Os','-c',root/'video/engine.c','-o','e.o'],check=True)
    sp.run(['gcc','-O1','-fshort-wchar',root/'video/source_mock.c','e.o','-o','mock'],check=True)
    sp.run(['./mock'],timeout=10,check=True)
    log=Path('we-video.log').read_text()
    assert 'Source position 0000000100000001' in log
    assert 'Source restore hr 80004005' in log
    assert 'Source result hr 80004005' in log
    assert 'Source position outside length 80070057' in log
    for value in ('76202c3165727574','29792e657a69536c','6d6f6f6c62203d2b','2f62696c2f757572'):
        assert f'Source position {value}' in log
    assert 'Source position recovered 0000000000000003' in log
    assert 'Source seek current second position 0000000000000003' in log
    assert 'Source seek current first position ffffffffffffffff' in log
    assert 'Source seek current validation hr 80004005' in log
