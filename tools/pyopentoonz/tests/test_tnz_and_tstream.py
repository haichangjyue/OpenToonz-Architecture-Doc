"""Tests for TIStream edge cases and realistic .tnz scene parsing."""

from __future__ import annotations

import unittest

from pyopentoonz import TStreamReader, parse_tnz_str, parse_tstream

REALISTIC_TNZ = r"""
<tnz framecount="24" version="71.1">
  <generator>
    "OpenToonz 1.7.1"
  </generator>
  <properties>
    <cameras>
      <camera>
        <cameraSize>16 9</cameraSize>
        <cameraRes>1920 1080</cameraRes>
        <cameraXPrevalence>1</cameraXPrevalence>
        <interestRect>0 0 -1 -1</interestRect>
      </camera>
    </cameras>
    <outputs>
      <output name="main">
        <range>0 23</range>
        <step>1</step>
        <shrink>1</shrink>
        <fps>24</fps>
        <path>"+outputs/shot_01.tif"</path>
        <bpp>32</bpp>
        <gamma>1.0</gamma>
        <timestretch>24 24</timestretch>
      </output>
    </outputs>
    <bgColor>255 255 255 0</bgColor>
    <markers>6 0</markers>
    <subsampling>1 1</subsampling>
    <fieldguide>12 1.77778</fieldguide>
  </properties>
  <levelSet>
    <levels>
      <level id='1'>
        "Hero&Line"
        <info dpiType="image"/>
        <path>"+drawings/Hero.tlv"</path>
      </level>
      <level id='2'>
        BG_Art
        <info dpix="120" dpiy="120"/>
        <path>"+extras/bg_forest.png"</path>
      </level>
      <soundLevel id='3'>
        Dialogue
        <type>sound</type>
        <path>"+inputs/voice.wav"</path>
      </soundLevel>
    </levels>
    <folder name="Cast" type="default">
      <levels>
        <level id='1'/>
        <level id='2'/>
      </levels>
    </folder>
  </levelSet>
  <xsheet>
    <columns>
      <levelColumn id='10'>
        <status>3</status>
        <camerastand_opacity>200</camerastand_opacity>
        <cells>
          <cell>0 4 <level id='1'/>0001 1</cell>
          <cell>4 2 <level id='1'/>0004 0</cell>
          <cell>6 3 <level id='1'/>0004 -1</cell>
          <cell>9 1 <level id='1'/>0001a 0</cell>
        </cells>
        <fx>
          <levelColumnFx id='11'>
            <params></params>
            <ports></ports>
            <dagNodePos>25000 25000</dagNodePos>
            <numberId>1</numberId>
            <name>LevelColumn</name>
            <fxId>""</fxId>
            <opened>0</opened>
          </levelColumnFx>
        </fx>
      </levelColumn>
      <levelColumn id='12'>
        <status>3</status>
        <cells>
          <cell>0 10 <level id='2'/>- 0</cell>
        </cells>
        <fx>
          <levelColumnFx id='13'>
            <params></params>
            <ports></ports>
            <name>BGColumn</name>
          </levelColumnFx>
        </fx>
      </levelColumn>
      <soundColumn id='14'>
        0.75 1
        <SoundCells>0 23 0 <soundLevel id='3'/></SoundCells>
        3
      </soundColumn>
    </columns>
    <pegbars>
      <pegbar id="Camera1" activeboth="yes">
        <parent handle="B" id="None" parentHandle="B"></parent>
        <isOpened>0</isOpened>
        <center>0 0 0 0</center>
        <status>0</status>
        <nodePos>24500 25550</nodePos>
        <camera>
          <cameraSize>16 9</cameraSize>
          <cameraRes>1920 1080</cameraRes>
        </camera>
      </pegbar>
      <pegbar id="Table">
        <parent handle="B" id="None" parentHandle="B"></parent>
        <center>0 0 0 0</center>
      </pegbar>
      <pegbar id="Peg1">
        <parent handle="B" id="Table" parentHandle="B"></parent>
        <name>MasterPeg</name>
        <center>1.5 -2.0 -3.25 4.5</center>
        <x>
          <default>0</default>
          <keyframes>
            <L>0 0</L>
            <S lnk="no" step="2">
              <prev>10 -3.33 0</prev>
              10 10 3.33 0
            </S>
          </keyframes>
        </x>
      </pegbar>
      <pegbar id="Col1">
        <parent handle="B" id="Peg1" parentHandle="H1"></parent>
        <center>0 0 0 0</center>
      </pegbar>
      <grid_dimension>1</grid_dimension>
    </pegbars>
    <fxnodes>
      <internal>
        <fxnode>
          <blurFx id='20'>
            <params></params>
            <ports>
              <Source>
                <levelColumnFx id='11'/>
              </Source>
            </ports>
            <dagNodePos>25100 25000</dagNodePos>
            <name>Blur01</name>
            <enabled>1</enabled>
          </blurFx>
        </fxnode>
      </internal>
      <terminal>
        <fxnode><blurFx id='20'/></fxnode>
        <fxnode><levelColumnFx id='13'/></fxnode>
      </terminal>
      <xsheet>
        <xsheetFx id='30'>
          <name>Xsheet</name>
        </xsheetFx>
      </xsheet>
      <output>
        <outputFx id='31'>
          <ports>
            <source><xsheetFx id='30'/></source>
          </ports>
          <name>Output</name>
        </outputFx>
      </output>
      <grid_dimension>1</grid_dimension>
    </fxnodes>
  </xsheet>
  <history>
    "| #    DATE: Time: 2026-01-01" "|| #    EDIT: Added Blur01"
  </history>
</tnz>
"""


class TestTnzScene(unittest.TestCase):
    def test_realistic_tnz_scene(self) -> None:
        sc = parse_tnz_str(REALISTIC_TNZ)
        self.assertEqual(sc.version, (71, 1))
        self.assertEqual(sc.frame_count, 24)
        self.assertEqual(sc.generator, "OpenToonz 1.7.1")

        # Camera & DPI
        self.assertEqual(len(sc.properties.cameras), 1)
        cam = sc.properties.cameras[0]
        self.assertEqual(cam.res, (1920, 1080))
        self.assertAlmostEqual(cam.dpi[0], 120.0, places=3)
        self.assertAlmostEqual(cam.dpi[1], 120.0, places=3)

        # Output
        main_out = sc.properties.outputs["main"]
        self.assertEqual(main_out.fps, 24.0)
        self.assertEqual(main_out.frame_range, (0, 23))
        self.assertEqual(main_out.path, "+outputs/shot_01.tif")

        # LevelSet & pointer resolution
        self.assertEqual(len(sc.levels), 3)
        lvl1 = sc.get_level_by_id(1)
        self.assertIsNotNone(lvl1)
        assert lvl1 is not None
        self.assertEqual(lvl1.name, "Hero&Line")
        self.assertEqual(lvl1.level_type, "TZP_XSHLEVEL")
        self.assertEqual(sc.levels[1].level_type, "OVL_XSHLEVEL")
        self.assertEqual(sc.levels[2].level_type, "SND_XSHLEVEL")
        self.assertEqual(sc.folders[0].level_ids, [1, 2])

        # Xsheet columns & cell expansion (RLE + inc=1, 0, -1, letter suffix, NO_FRAME "-")
        self.assertEqual(len(sc.xsheet.columns), 3)
        c0 = sc.xsheet.columns[0]
        self.assertEqual(c0.opacity, 200)
        expanded = c0.expand_cells()
        self.assertEqual(
            [(e.row, e.level_id, e.fid) for e in expanded],
            [
                (0, 1, "0001"),
                (1, 1, "0002"),
                (2, 1, "0003"),
                (3, 1, "0004"),
                (4, 1, "0004"),
                (5, 1, "0004"),
                (6, 1, "0004"),
                (7, 1, "0003"),
                (8, 1, "0002"),
                (9, 1, "0001a"),
            ],
        )

        # NO_FRAME "-" column
        c1 = sc.xsheet.columns[1]
        exp1 = c1.expand_cells()
        self.assertEqual(len(exp1), 10)
        self.assertTrue(all(e.fid == "-" for e in exp1))

        # Sound column
        c2 = sc.xsheet.columns[2]
        self.assertEqual(c2.column_type, "soundColumn")
        self.assertAlmostEqual(c2.volume, 0.75)
        self.assertEqual(len(c2.sound_cells), 1)
        self.assertEqual(c2.sound_cells[0].level_id, 3)

        # Pegbars, center offset negation, keyframes
        pegs = {p.object_id: p for p in sc.xsheet.pegbars}
        peg1 = pegs["Peg1"]
        self.assertEqual(peg1.parent_id, "Table")
        self.assertEqual(peg1.center, (1.5, -2.0))
        # -(-3.25) = 3.25, -(4.5) = -4.5
        self.assertEqual(peg1.offset, (3.25, -4.5))
        xkfs = peg1.channels["x"].keyframes
        self.assertEqual(len(xkfs), 2)
        self.assertEqual(xkfs[0].seg_type, "L")
        self.assertEqual(xkfs[1].seg_type, "S")
        self.assertFalse(xkfs[1].linked)
        self.assertEqual(xkfs[1].step, 2)
        self.assertEqual(xkfs[1].prev_value, 10.0)
        self.assertEqual(xkfs[1].speed_in, (-3.33, 0.0))
        self.assertEqual(xkfs[1].speed_out, (3.33, 0.0))

        self.assertEqual(pegs["Col1"].parent_id, "Peg1")
        self.assertEqual(pegs["Col1"].parent_handle, "H1")

        # FX DAG topology
        dag = sc.xsheet.fx_dag
        self.assertEqual(len(dag.internal), 1)
        blur = dag.internal[0]
        self.assertEqual(blur.tag, "blurFx")
        self.assertEqual(blur.ports["Source"], 11)
        self.assertEqual(dag.terminal_ids, [20, 13])
        self.assertIsNotNone(dag.xsheet_fx)
        assert dag.xsheet_fx is not None
        self.assertEqual(dag.xsheet_fx.persist_id, 30)
        self.assertEqual(dag.outputs[0].ports["source"], 30)

        # History concatenation
        self.assertIn("Added Blur01", sc.history)

    def test_sound_text_column_and_level(self) -> None:
        # Exact QA repro
        repro = (
            '<tnz><xsheet><columns>'
            '<soundTextColumn id="1"><cells>'
            '<cell>"0-5" 1 <soundTextLevel id="2"></soundTextLevel></cell>'
            '</cells></soundTextColumn>'
            '</columns></xsheet></tnz>'
        )
        sc = parse_tnz_str(repro)
        self.assertEqual(len(sc.xsheet.columns), 1)
        col = sc.xsheet.columns[0]
        self.assertEqual(col.column_type, "soundTextColumn")
        self.assertEqual(len(col.cell_runs), 1)
        self.assertEqual(col.cell_runs[0].start_row, 0)
        self.assertEqual(col.cell_runs[0].count, 6)
        self.assertEqual(col.cell_runs[0].level_id, 2)
        self.assertEqual(col.cell_runs[0].start_fid, "1")
        expanded = col.expand_cells()
        self.assertEqual([(e.row, e.level_id, e.fid) for e in expanded], [(r, 2, "1") for r in range(6)])
        lvl = sc.get_level_by_id(2)
        self.assertIsNotNone(lvl)
        assert lvl is not None
        self.assertEqual(lvl.tag, "soundTextLevel")
        self.assertEqual(lvl.level_type, "SND_TXT_XSHLEVEL")

        # Full soundTextLevel with <frame> entries and single-row + range cells
        full = """
<tnz version="71.1">
  <levelSet>
    <levels>
      <soundTextLevel id="2">
        DialogueText
        <frame>"Hello world"</frame>
        <frame>Bye</frame>
        <type>textSound</type>
      </soundTextLevel>
    </levels>
  </levelSet>
  <xsheet>
    <columns>
      <soundTextColumn id="1">
        <cells>
          <cell>0 1 <soundTextLevel id="2"/></cell>
          <cell>"1-3" 2 <soundTextLevel id="2"/></cell>
        </cells>
      </soundTextColumn>
    </columns>
  </xsheet>
</tnz>
"""
        sc2 = parse_tnz_str(full)
        lvl2 = sc2.get_level_by_id(2)
        assert lvl2 is not None
        self.assertEqual(lvl2.name, "DialogueText")
        self.assertEqual(lvl2.frames_text, ["Hello world", "Bye"])
        exp2 = sc2.xsheet.columns[0].expand_cells()
        self.assertEqual(
            [(e.row, e.level_id, e.fid) for e in exp2],
            [(0, 2, "1"), (1, 2, "2"), (2, 2, "2"), (3, 2, "2")],
        )


class TestTStreamEdgeCases(unittest.TestCase):
    def test_unescaped_amp_lt_adjacent_quotes_and_bare_attrs(self) -> None:
        raw = r"""
<!-- comment with <fake> tags -->
<1root flag attr="a\"b\\c\'d">
  <item>"|-123-0"color_0 R&D 3 < 5</item>
  <path>"C:\Users\Anim\shot.tlv"</path>
</1root>
"""
        node = parse_tstream(raw)
        self.assertEqual(node.tag, "1root")
        self.assertEqual(node.attrs["flag"], "")
        self.assertEqual(node.attrs["attr"], "a\"b\\c'd")

        r = TStreamReader(raw)
        root = r.match_tag()
        assert root is not None
        item = r.match_tag()
        assert item is not None
        self.assertEqual(r.read_string(), "|-123-0")
        self.assertEqual(r.read_string(), "color_0")
        self.assertEqual(r.read_string(), "R&D")
        self.assertEqual(r.read_token(), "3")
        self.assertEqual(r.read_token(), "<")
        self.assertEqual(r.read_token(), "5")
        r.match_end_tag()

        ptag = r.match_tag()
        assert ptag is not None
        self.assertEqual(r.read_filepath(), r"C:\Users\Anim\shot.tlv")
        r.match_end_tag()
        r.match_end_tag()

    def test_windows_tostream_escaped_filepath(self) -> None:
        raw = r'''<path>"+drawings\\A.tlv"</path><path>"+outputs\\.tif"</path><path>"a\"b\\c.tlv"</path>'''
        r = TStreamReader(raw)
        for expected in (r"+drawings\A.tlv", r"+outputs\.tif", 'a"b\\c.tlv'):
            tag = r.match_tag()
            assert tag is not None and tag.name == "path"
            self.assertEqual(r.read_filepath(), expected)
            r.match_end_tag()

    def test_literal_lt_with_space_not_parsed_as_tag(self) -> None:
        node = parse_tstream("<root><expr>x < 10 and y > 5</expr></root>")
        self.assertEqual(node.tag, "root")
        self.assertEqual(len(node.children), 1)
        expr = node.children[0]
        assert not isinstance(expr, str)
        self.assertEqual(expr.tag, "expr")
        self.assertEqual(expr.children, ["x", "<", "10", "and", "y", ">", "5"])


if __name__ == "__main__":
    unittest.main()
