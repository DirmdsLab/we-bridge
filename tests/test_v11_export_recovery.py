"""Regression: a global PSI spike must not cancel an active MP4 handshake.

The v14 host keeps the working v11 encoder while reading GUI snapshots
from the newer UI bridge.  No Wine process or actual Workshop assets required.
"""
import inspect
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import host
import export_guard


class ExportRecovery(unittest.TestCase):
    def test_old_guard_would_abort_at_user_psi(self):
        sample=dict(available_mib=2205,psi_full_pct=5,rss_mib=226,
                    storage_mib=5,cpu=70,gpu=45,junction=-1,
                    io_full_pct=0,swap_mib=2608)
        self.assertEqual(export_guard.reason(sample), 'memory_stall')
        # A transient system-wide stall is advisory. It no longer calls kill().
        self.assertNotIn('export_guard', inspect.getsource(host.task))
        self.assertNotIn('export_guard', inspect.getsource(host.serve))
        self.assertNotIn('guard.monitor', inspect.getsource(host.task))

    def test_v11_handshake_and_modern_settings_remain(self):
        encode=inspect.getsource(host.task)
        serve=inspect.getsource(host.serve)
        self.assertIn("'-preset','veryfast','-crf','18'", encode)
        self.assertIn("'-movflags','+faststart'",encode)
        self.assertIn('put(mm,2)',encode)
        self.assertNotIn('interval=',encode)
        self.assertNotIn('rc-lookahead=0',encode)
        self.assertIn('desktop_filters(desktop or {})',encode)
        self.assertIn('args.settings.export_values()',serve)
        self.assertIn('args.settings.during_encoding()',serve)
        self.assertIn('decoder.exporting()',serve)
        self.assertIn("getattr(args,'old_frames'",serve)

if __name__=='__main__':unittest.main()
