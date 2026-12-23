# pylint: skip-file
"""
Test that glyphs and strands can be traced back to the source text
"""
from pathlib import Path
import pytest
from rivulet.riv_parser import Parser

PROGRAMS = sorted((Path(__file__).parent.parent / "programs").glob("*.riv"))


def _all_strands(glyph):
    "Every strand in a glyph, including those nested in other strands"
    for token in glyph["tokens"]:
        yield token
        if token["action"]:
            yield token["action"]
        if token.get("second"):
            yield token["second"]


def _assert_cells_match_source(program):
    lines = program.splitlines()
    glyphs = Parser().parse_program(program)
    for glyph in glyphs:
        for strand in _all_strands(glyph):
            for cell in [strand] + strand["cells"]:
                row = glyph["source"]["y"] + cell["y"]
                col = glyph["source"]["x"] + cell["x"]
                # a strand start holds a list of equivalent symbols
                assert lines[row][col] in cell["symbol"]
    return glyphs


@pytest.mark.parametrize("path", PROGRAMS, ids=lambda p: p.stem)
def test_sample_programs_match_source(path):
    _assert_cells_match_source(path.read_text(encoding="utf-8"))


@pytest.mark.parametrize("path", PROGRAMS, ids=lambda p: p.stem)
def test_strand_ids_are_unique(path):
    glyphs = Parser().parse_program(path.read_text(encoding="utf-8"))
    ids = [s["id"] for g in glyphs for s in _all_strands(g)]
    assert len(ids) == len(set(ids))


# line numbers, a level 2 glyph, and a second glyph on the same lines
side_by_side = """1 ╵╰──╮   ╵╵╰──╮
2   ╴─╯╷     ╴─╯╷"""

def test_side_by_side_glyphs():
    glyphs = _assert_cells_match_source(side_by_side)
    assert [g["id"] for g in glyphs] == [0, 1]
    assert glyphs[0]["source"] == {"x": 2, "y": 0}
    assert glyphs[1]["source"] == {"x": 10, "y": 0}
    assert glyphs[1]["level"] == 2
    assert glyphs[0]["tokens"][0]["id"] == "g0-s0"
    assert glyphs[1]["tokens"][0]["id"] == "g1-s0"


@pytest.mark.parametrize("prefix, row", [("\n", 1), ("   \n", 1), ("\n\n", 2), ("a comment\n", 1)])
def test_lines_before_first_glyph(prefix, row):
    glyphs = _assert_cells_match_source(prefix + side_by_side)
    assert glyphs[0]["source"] == {"x": 2, "y": row}


# != 0 test, where the second strand starts partway along a line
horizontal_question = """
 1 ╵╰──╮ ───┐
 2    ─╯  ╰─╯╷

 1 ╵╵ ╰─
 2         ╷
 3         │
 5     ╭───╯
 7     ╰─╶───╮
11           │  ╷
"""

def test_horizontal_question_break():
    glyphs = _assert_cells_match_source(horizontal_question)
    question = glyphs[1]["tokens"][-1]
    assert question["second"]["horizontal_start"]
    assert question["id"] != question["second"]["id"]


def test_no_glyph_error_is_unchanged():
    from rivulet.riv_exceptions import RivuletSyntaxError
    with pytest.raises(RivuletSyntaxError):
        Parser().parse_program("\n\n")
