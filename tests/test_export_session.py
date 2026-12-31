"""Synthetic log fixtures. No personal paths, UI copies or dumps."""
from pathlib import Path
import contextlib, io, sys, tempfile, unittest, subprocess
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import report


class ExportSession(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        panel=self.root/'we-bridge'
        panel.mkdir()
        (self.root/'bin').mkdir()
        self.writer=self.root/'bin/we-export.log'
        self.writer.write_text('MP4 delivered, frame count (hex) 00000384\n')
        (panel/'launch.log').write_text('Writer log offset = %d\n'%self.writer.stat().st_size)
        (panel/'session.log').write_text('GUI exit PID = 492\nGUI exit code = 3221226505\n')

    def show(self):
        return subprocess.check_output([sys.executable,report.__file__,'--we',self.root],text=True)

    def test_writer_cursor(self):
        msg=self.show()
        self.assertIn('fast-fail 0xc0000409',msg)
        self.assertNotIn('MP4 delivered',msg)
        self.assertIn('Tidak ada aktivitas writer',msg)
        with self.writer.open('a') as f:f.write('BeginWriting, waiting for FFmpeg host 00000f00\n')
        msg=self.show()
        self.assertIn('BeginWriting',msg)
        self.assertNotIn('MP4 delivered',msg)

    def test_subcode_is_thread_scoped(self):
        log=self.root/'test.log'
        log.write_text("""1.010:01ec:0250:trace:seh:dispatch_exception code=c0000409 flags=1 addr=0000000140123456
1.011:01ec:0251:trace:seh:dispatch_exception info[0]=0000000000000002
1.012:01ec:0250:trace:seh:dispatch_exception info[0]=0000000000000007
1.013:01ec:0250:trace:seh:dispatch_exception info[1]=0000000000000008
1.014:01ec:0250:warn:seh:virtual_unwind backtrace: 0000000140123456: L"wallpaperui.exe" + 0000000000123456.
""")
        with contextlib.redirect_stdout(io.StringIO()) as out:report.inspect_log(log,uipids={492})
        msg=out.getvalue()
        self.assertIn('subcode=7',msg)
        self.assertNotIn('subcode=2',msg)
        self.assertIn('wallpaperui.exe+0x123456',msg)
