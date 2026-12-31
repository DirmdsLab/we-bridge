"""Regression checks for v16's conservative GUI bridge change."""
import hashlib
import re
import sys
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]

class V16GuiContainment(unittest.TestCase):
    def test_color_keys_are_native_not_legacy(self):
        js=(ROOT/'gui/properties.js').read_text()
        host=(ROOT/'host.py').read_text()
        self.assertIn('"wec_sa"',js)
        self.assertNotIn('"wec_sat"',js)
        self.assertIn("'wec_sa'",host)
        self.assertIn('"schemecolor"',js)
        self.assertIn('"wcc_v"',js)
    def test_no_unverified_scheme_color_insertion(self):
        js=(ROOT/'gui/properties.js').read_text()
        # This guard prevents the v15 unverified exception from changing an
        # absent native property. In-place typed updates remain supported.
        self.assertRegex(js,r'volume\|schemecolor\|audioprocessing\|mouseparallax')
        self.assertNotIn('Object.assign({},f,{value})',js)
        self.assertNotIn('function normalizeColor(value)',js)
    def test_handshake_and_userenv_unchanged(self):
        # Detect a future unintended patch of these established integration paths.
        host=(ROOT/'host.py').read_text()
        self.assertIn('EXPORT encoder v11 handshake',host)
        launch=(ROOT/'launch.sh').read_text()
        self.assertIn('Unsafe sandbox override rejected',launch)
        self.assertIn('GUI bridge active: managed userenv proxy',launch)
    def test_report_identifies_gui_violation_separately(self):
        report=(ROOT/'report.py').read_text()
        self.assertIn('PERINGATAN: wallpaperui.exe keluar 0xc0000005',report)
        self.assertIn('Renderer/ekspor belum terbukti bermasalah',report)
        self.assertTrue(re.search(r'GUI exit code = 3221225477',report))

if __name__=='__main__':unittest.main()
