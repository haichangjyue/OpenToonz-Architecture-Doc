"""CLI smoke tests on synthetic and real OpenToonz files."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Optional

PKG_ROOT = Path(__file__).resolve().parent.parent


def _get_opentoonz_stuff_dir() -> Optional[Path]:
    stuff = os.environ.get("OPENTOONZ_STUFF_DIR")
    if stuff:
        return Path(stuff)
    repo = os.environ.get("OPENTOONZ_REPO")
    if repo:
        return Path(os.path.join(repo, "stuff"))
    return None


OPENTOONZ_STUFF = _get_opentoonz_stuff_dir()
HAS_OPENTOONZ_STUFF = OPENTOONZ_STUFF is not None and OPENTOONZ_STUFF.is_dir()


class TestCliSmoke(unittest.TestCase):
    def _run_cli(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-m", "pyopentoonz", *args],
            cwd=str(PKG_ROOT),
            capture_output=True,
            text=True,
            check=False,
        )

    def test_inspect_synthetic_tpl_and_tnz(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            tpl_path = tmp / "sample.tpl"
            tpl_path.write_text(
                "<palette><version>71 0</version><styles>"
                "<style>color_0 3 255 255 255 0</style>"
                "<style>_ink 3 10 20 30 255</style>"
                "</styles><stylepages><page><name>colors</name><indices>0 1</indices></page></stylepages>"
                "</palette>\n",
                encoding="utf-8",
            )
            res_tpl = self._run_cli("inspect", str(tpl_path), "--json")
            self.assertEqual(res_tpl.returncode, 0, res_tpl.stderr)
            tpl_data = json.loads(res_tpl.stdout)
            self.assertEqual(tpl_data["format"], "tpl")
            self.assertEqual(tpl_data["style_count"], 2)
            self.assertEqual(tpl_data["sample_styles"][1]["name"], "ink")

            tnz_path = tmp / "sample.tnz"
            tnz_path.write_text(
                '<tnz framecount="12" version="71.1">'
                '<generator>"OpenToonz 1.7.1"</generator>'
                "<xsheet><columns>"
                '<soundTextColumn id="1"><cells>'
                '<cell>"0-5" 1 <soundTextLevel id="2"></soundTextLevel></cell>'
                "</cells></soundTextColumn>"
                "</columns></xsheet></tnz>\n",
                encoding="utf-8",
            )
            res_tnz = self._run_cli("inspect", str(tnz_path), "--json")
            self.assertEqual(res_tnz.returncode, 0, res_tnz.stderr)
            tnz_data = json.loads(res_tnz.stdout)
            self.assertEqual(tnz_data["format"], "tnz")
            self.assertEqual(tnz_data["frame_count"], 12)
            self.assertEqual(tnz_data["column_count"], 1)

            res_human = self._run_cli("inspect", str(tnz_path))
            self.assertEqual(res_human.returncode, 0, res_human.stderr)
            self.assertIn("Format : TNZ", res_human.stdout)

    @unittest.skipUnless(
        HAS_OPENTOONZ_STUFF,
        "Set OPENTOONZ_STUFF_DIR to run real OpenToonz asset tests",
    )
    def test_inspect_real_tpl_json(self) -> None:
        assert OPENTOONZ_STUFF is not None
        skin_tpl = OPENTOONZ_STUFF / "studiopalette" / "Global Palettes" / "skin.tpl"
        res = self._run_cli("inspect", str(skin_tpl), "--json")
        self.assertEqual(res.returncode, 0, res.stderr)
        data = json.loads(res.stdout)
        self.assertEqual(data["format"], "tpl")
        self.assertEqual(data["style_count"], 25)
        self.assertEqual(data["page_count"], 1)

    @unittest.skipUnless(
        HAS_OPENTOONZ_STUFF,
        "Set OPENTOONZ_STUFF_DIR to run real OpenToonz asset tests",
    )
    def test_inspect_real_pli_json_and_human(self) -> None:
        assert OPENTOONZ_STUFF is not None
        circle_pli = OPENTOONZ_STUFF / "library" / "vector brushes" / "circle.pli"
        otlogo_pli = OPENTOONZ_STUFF / "library" / "vector brushes" / "otlogo.pli"

        res_json = self._run_cli("inspect", str(circle_pli), "--json")
        self.assertEqual(res_json.returncode, 0, res_json.stderr)
        data = json.loads(res_json.stdout)
        self.assertEqual(data["format"], "pli")
        self.assertEqual(data["magic"], "PLIM")
        self.assertEqual(data["frame_count"], 1)
        self.assertEqual(data["total_strokes"], 1)
        self.assertEqual(data["total_curves"], 8)

        res_logo = self._run_cli("inspect", str(otlogo_pli), "--json")
        self.assertEqual(res_logo.returncode, 0, res_logo.stderr)
        logo = json.loads(res_logo.stdout)
        self.assertEqual(logo["style_count"], 6)
        self.assertGreater(logo["total_strokes"], 1)

        res_human = self._run_cli("inspect", str(circle_pli))
        self.assertEqual(res_human.returncode, 0, res_human.stderr)
        self.assertIn("Format : PLI", res_human.stdout)


if __name__ == "__main__":
    unittest.main()
