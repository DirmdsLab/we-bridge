"""No Steam or hardware load is required for resource guard tests."""
import sys, tempfile, unittest, subprocess as sp
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import export_guard as guard

class Protection(unittest.TestCase):
    def setUp(self):
        self.good=dict(available_mib=3000,psi_full_pct=0,rss_mib=100,storage_mib=0,
                       cpu=50,gpu=50,junction=50)

    def test_limits(self):
        self.assertFalse(guard.reason(self.good))
        for key,val in dict(available_mib=1000,io_full_pct=15,psi_full_pct=5,rss_mib=1024,storage_mib=128,
                            cpu=85,gpu=85,junction=95).items():
            with self.subTest(key=key):
                self.assertTrue(guard.reason({**self.good,key:val}))
        self.assertTrue(guard.reason(dict(self.good,available_mib=1800),True))
        self.assertFalse(guard.reason(dict(self.good,available_mib=1800)))

    def test_sysfs(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t)
            for i,(driver,label,temp) in enumerate([('k10temp','Tctl',77000),('amdgpu','edge',58000),
                                                    ('amdgpu','junction',92000),('unknown','CPU',99000)]):
                d=root/f'hwmon{i}'
                d.mkdir()
                (d/'name').write_text(driver)
                (d/'temp1_input').write_text(str(temp))
                (d/'temp1_label').write_text(label)
            (root/'meminfo').write_text('MemAvailable: 4194304 kB')
            (root/'pressure').mkdir()
            (root/'pressure/memory').write_text('some avg10=90.00\nfull avg10=2.16')
            (root/'21').mkdir()
            (root/'21/io').write_text('rchar: 8398393588\nread_bytes: 1718140928\n')
            data=guard.snapshot(21,guard.sensors(root),root)
            self.assertEqual([data[k] for k in ['cpu','gpu','junction','available_mib','psi_full_pct']],[77,58,92,4096,2])
            self.assertEqual(guard.reason(data),'encoder_reads')
            (root/'21/io').write_text('rchar: 8398393588\nread_bytes: 0')
            self.assertFalse(guard.reason(guard.snapshot(21,[],root)))

    def test_blocked_pipe(self):
        # Simulate an encoder that stops consuming its input.
        g=guard.Guard(lambda *args:None)
        with sp.Popen([sys.executable,'-c','import time;time.sleep(3)'],stdin=sp.PIPE) as proc:
            with patch.object(guard,'snapshot',return_value=dict(self.good,cpu=88)):
                with self.assertRaisesRegex(guard.Stopped,'cpu_limit'):
                    with g.monitor(proc):
                        proc.stdin.write(bytes(2**21))
            self.assertEqual(proc.wait(),-9)
            self.assertFalse(g.worker.is_alive())

    def test_post_export_never_signals_process(self):
        log=[]
        g=guard.Guard(lambda *args:log.append(args))
        with patch.object(guard,'snapshot',return_value=dict(self.good,io_full_pct=20)):
            self.assertEqual(g.after_job(),'io_stall')
        self.assertEqual(log[0][:2],('EXPORT guard','after_io_stall'))
