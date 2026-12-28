"""Tests for .tpl palette parsing against ALL 9 real OpenToonz studio palettes + unit fixtures."""

from __future__ import annotations

import os
import unittest
from pathlib import Path
from typing import Optional

from pyopentoonz import parse_tpl, parse_tpl_str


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


@unittest.skipUnless(
    HAS_OPENTOONZ_STUFF,
    "Set OPENTOONZ_STUFF_DIR to run real OpenToonz asset tests",
)
class TestRealTplFiles(unittest.TestCase):
    def test_all_9_real_tpl_files_parse_cleanly(self) -> None:
        assert OPENTOONZ_STUFF is not None
        studio_palette_dir = OPENTOONZ_STUFF / "studiopalette"
        tpl_files = sorted(studio_palette_dir.rglob("*.tpl"))
        self.assertEqual(len(tpl_files), 9, f"Expected 9 real .tpl files, found {len(tpl_files)}")

        for tpl_path in tpl_files:
            with self.subTest(file=tpl_path.name):
                pal = parse_tpl(tpl_path)
                self.assertGreater(len(pal.styles), 0, f"{tpl_path.name} had no styles")
                self.assertGreater(len(pal.pages), 0, f"{tpl_path.name} had no pages")
                # style_id 0 is always transparent background
                s0 = pal.styles[0]
                self.assertEqual(s0.style_id, 0)
                self.assertEqual(s0.rgba[3], 0, f"{tpl_path.name} style 0 alpha should be 0")

    def test_skin_tpl_exact_details(self) -> None:
        assert OPENTOONZ_STUFF is not None
        studio_palette_dir = OPENTOONZ_STUFF / "studiopalette"
        skin = parse_tpl(studio_palette_dir / "Global Palettes" / "skin.tpl")
        self.assertEqual(skin.version, (71, 0))
        self.assertEqual(skin.global_name, "1464902653_15724")
        self.assertEqual(len(skin.styles), 25)
        self.assertEqual(skin.styles[0].global_name, "-1464902653_15724-0")
        self.assertEqual(skin.styles[0].name, "color_0")
        self.assertEqual(skin.styles[0].tag_id, 3)
        self.assertEqual(skin.styles[0].rgba, (255, 255, 255, 0))
        self.assertEqual(skin.styles[1].name, "color_1")
        self.assertEqual(skin.styles[1].rgba, (45, 34, 30, 255))
        self.assertEqual(skin.pages[0].name, "colors")
        self.assertEqual(len(skin.pages[0].indices), 25)
        self.assertEqual(skin.shortcuts[0], 0)
        self.assertEqual(skin.shortcuts[1], 1)
        self.assertEqual(skin.shortcuts[2], -1)

    def test_toonz_vector_palette_defaults(self) -> None:
        assert OPENTOONZ_STUFF is not None
        studio_palette_dir = OPENTOONZ_STUFF / "studiopalette"
        vec = parse_tpl(
            studio_palette_dir / "Global Palettes" / "Default Palettes" / "Toonz_Vector_Palette.tpl"
        )
        self.assertEqual(vec.persist_id, 1)
        self.assertEqual(vec.version, (71, 0))
        self.assertEqual(len(vec.styles), 2)
        self.assertEqual(vec.styles[1].rgba, (0, 0, 0, 255))
        self.assertEqual(vec.shortcuts[0], -1)
        self.assertEqual(vec.shortcuts[1], 0)
        self.assertEqual(vec.shortcuts[2], 1)

    def test_cleanup_legacy_without_version_tag(self) -> None:
        assert OPENTOONZ_STUFF is not None
        studio_palette_dir = OPENTOONZ_STUFF / "studiopalette"
        legacy = parse_tpl(studio_palette_dir / "cleanup_legacy.tpl")
        self.assertEqual(legacy.version, (0, 0))
        self.assertEqual(legacy.styles[0].name, "bg")
        self.assertGreater(len(legacy.styles), 50)


class TestTplFeatures(unittest.TestCase):
    def test_flags_orig_name_animation_lock_and_special_styles(self) -> None:
        tpl_text = """
<palette name="999_1">
  <version>71 0</version>
  <refImgPath fids="1,2">"+extras/model.png"</refImgPath>
  <styles>
    <style>color_0 3 255 255 255 0</style>
    <style>_1 "|-999_1-1"@@orig_ink _123ink 3 10 20 30 255</style>
    <style>tex 4 "textures/paper.png" 200 180 160 255 1 0 1 0 0 0 1</style>
    <style>mp 4001 "brushes/ink.myb" 15 25 35 255 1 "radius" 2.5</style>
  </styles>
  <stylepages>
    <page><name>Main</name><indices>0 1 2 3</indices></page>
  </stylepages>
  <animation>
    <style id="1">
      <keyframe frame="0">123ink 3 10 20 30 255</keyframe>
      <keyframe frame="12">123ink 3 250 100 50 255</keyframe>
    </style>
    <style id="2">
      <keycolor frame="5">1 2 3 255</keycolor>
    </style>
  </animation>
  <lock>1</lock>
</palette>
"""
        pal = parse_tpl_str(tpl_text)
        self.assertTrue(pal.locked)
        self.assertEqual(pal.ref_img_path, "+extras/model.png")
        self.assertEqual(pal.ref_img_fids, "1,2")
        # Default shortcuts populated when <shortcuts> omitted
        self.assertEqual(pal.shortcuts, {i: i for i in range(10)})

        s1 = pal.styles[1]
        self.assertEqual(s1.flags, 1)
        self.assertEqual(s1.global_name, "-999_1-1")
        self.assertEqual(s1.original_name, "orig_ink")
        self.assertTrue(s1.is_edited)
        self.assertEqual(s1.name, "123ink")  # leading '_' stripped before digit
        self.assertEqual(s1.rgba, (10, 20, 30, 255))

        s2 = pal.styles[2]
        self.assertEqual(s2.tag_id, 4)
        self.assertEqual(s2.texture_path, "textures/paper.png")
        self.assertEqual(s2.rgba, (200, 180, 160, 255))

        s3 = pal.styles[3]
        self.assertEqual(s3.tag_id, 4001)
        self.assertEqual(s3.brush_path, "brushes/ink.myb")
        self.assertEqual(s3.rgba, (15, 25, 35, 255))

        self.assertEqual(len(pal.animation[1]), 2)
        self.assertEqual(pal.animation[1][1].frame, 12)
        self.assertEqual(pal.animation[1][1].style.rgba, (250, 100, 50, 255))
        self.assertEqual(pal.animation[2][0].style.rgba, (1, 2, 3, 255))

    def test_leading_underscore_stripped_unconditionally(self) -> None:
        tpl_text = """
<palette>
  <version>71 0</version>
  <styles>
    <style>color_0 3 255 255 255 0</style>
    <style>_ink 3 10 20 30 255</style>
  </styles>
</palette>
"""
        pal = parse_tpl_str(tpl_text)
        self.assertEqual(pal.styles[1].name, "ink")
        self.assertEqual(pal.styles[1].rgba, (10, 20, 30, 255))


if __name__ == "__main__":
    unittest.main()
