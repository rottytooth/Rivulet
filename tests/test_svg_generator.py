# pylint: skip-file
"""
Test the SVG drawn from a program
"""
from pathlib import Path
import xml.etree.ElementTree as ET
import pytest
from rivulet.riv_parser import Parser
from rivulet.riv_svg_generator import SvgGenerator
from rivulet.riv_themes import Themes

PROGRAMS = sorted((Path(__file__).parent.parent / "programs").glob("*.riv"))


@pytest.mark.parametrize("path", PROGRAMS, ids=lambda p: p.stem)
def test_paths_have_strand_ids(path, tmp_path):
    glyphs = Parser().parse_program(path.read_text(encoding="utf-8"))
    outfile = tmp_path / "out.svg"
    SvgGenerator(Themes["default"]).generate(glyphs, str(outfile))

    # an action or second question strand is drawn in the path of the strand it belongs to
    expected = [token["id"] for glyph in glyphs for token in glyph["tokens"]]
    paths = ET.parse(outfile).iter("{http://www.w3.org/2000/svg}path")
    assert [p.get("id") for p in paths if p.get("id")] == expected
