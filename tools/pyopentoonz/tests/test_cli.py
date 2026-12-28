"""CLI smoke tests on real OpenToonz .tpl and .pli files."""

from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

PKG_ROOT = Path(__file__).resolve().parent.parent
SKIN_TPL = Path("/home/changjyue/projects/OpenToonz/stuff/studiopalette/Global Palettes/skin.tpl")
CIRCLE_PLI = Path("/home/changjyue/projects/OpenToonz/stuff/library/vector brushes/circle.pli")
OTLOGO_PLI = Path("/home/changjyue/projects/OpenToonz/stuff/library/vector brushes/otlogo.pli")


class TestCliSmoke(unittest.TestCase):
    def _run_cli(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-m", "pyopentoonz", *args],
            cwd=str(PKG_ROOT),
            capture_output=True,
            text=True,
            check=False,
        )

    def test_inspect_real_tpl_json(self) -> None:
        res = self._run_cli("inspect", str(SKIN_TPL), "--json")
        self.assertEqual(res.returncode, 0, res.stderr)
        data = json.loads(res.stdout)
        self.assertEqual(data["format"], "tpl")
        self.assertEqual(data["style_count"], 25)
        self.assertEqual(data["page_count"], 1)

    def test_inspect_real_pli_json_and_human(self) -> None:
        res_json = self._run_cli("inspect", str(CIRCLE_PLI), "--json")
        self.assertEqual(res_json.returncode, 0, res_json.stderr)
        data = json.loads(res_json.stdout)
        self.assertEqual(data["format"], "pli")
        self.assertEqual(data["magic"], "PLIM")
        self.assertEqual(data["frame_count"], 1)
        self.assertEqual(data["total_strokes"], 1)
        self.assertEqual(data["total_curves"], 8)

        res_logo = self._run_cli("inspect", str(OTLOGO_PLI), "--json")
        self.assertEqual(res_logo.returncode, 0, res_logo.stderr)
        logo = json.loads(res_logo.stdout)
        self.assertEqual(logo["style_count"], 6)
        self.assertGreater(logo["total_strokes"], 1)

        res_human = self._run_cli("inspect", str(CIRCLE_PLI))
        self.assertEqual(res_human.returncode, 0, res_human.stderr)
        self.assertIn("Format : PLI", res_human.stdout)


if __name__ == "__main__":
    unittest.main()
