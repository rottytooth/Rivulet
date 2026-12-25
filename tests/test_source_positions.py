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


two_glyphs_with_errors = """
 1 ╵╰──     ╵╰──
 2             ╶╮
 3  ╭╴         ╭╯
 5  │
 7  │
11  ╷  ╷         ╷
"""

def _errors(program):
    from rivulet.riv_exceptions import RivuletError
    errors = []
    try:
        Parser().parse_program(program, errors)
    except RivuletError as e:
        errors.append(e)
    return errors

def test_error_positions():
    "Errors in each glyph are found, with the position in the source of the strand at fault"
    errors = _errors(two_glyphs_with_errors)
    lines = two_glyphs_with_errors.splitlines()
    assert len(errors) == 2
    assert "needs a reference strand" in str(errors[0])
    assert errors[0].position == (1, lines[1].index("╰"))
    assert str(errors[0]).startswith("SYNTAX ERROR: Glyph 1, line 1: ")
    assert str(errors[1]).startswith("SYNTAX ERROR: Glyph 2, line ")
    assert "The strand has a hook at both ends" in str(errors[1])
    assert errors[1].position[0] in (2, 3) and errors[1].position[1] > lines[1].rindex("╰")

@pytest.mark.parametrize("blank_lines", [0, 1])
def test_unmatched_glyph_position(blank_lines):
    program = "\n" * blank_lines + "\n".join([" 1 ╵╰──", " 2", " 3    ╷", "", " 1  ╵╰──", " 2"])
    errors = _errors(program)
    assert len(errors) == 1
    assert "no matching end" in str(errors[0])
    assert errors[0].position == (blank_lines + 4, 4)

def test_first_error_is_raised():
    from rivulet.riv_exceptions import RivuletSyntaxError
    with pytest.raises(RivuletSyntaxError, match="needs a reference strand"):
        Parser().parse_program(two_glyphs_with_errors)

actions_with_and_without_data = """
 1 ╵╰─╮  ╰─╮
 2  ╴─╯  ╴─╯
 3  ╭╴      ╭╴
 5  │       │
 7  │       │
11             ╷
"""

def test_unused_actions():
    "An action whose hook is not in line with that of a data strand is not run, but can be reported"
    [glyph] = Parser().parse_program(actions_with_and_without_data)
    assert [bool(t["action"]) for t in glyph["tokens"]] == [True, False]
    [action] = glyph["unused_actions"]
    assert (action["y"], action["x"], action["vert_value"]) == (2, 9, 2)

def test_no_unused_actions():
    [glyph] = Parser().parse_program(actions_with_and_without_data.replace("╭╴      ╭╴", "╭╴   ╭╴   ").replace("│       │", "│    │   "))
    assert all(t["action"] for t in glyph["tokens"])
    assert glyph["unused_actions"] == []

action_in_first_column = """
 1 ╵
 2
 3 ╰──
 5 ╭╴
 7 │
11 │
13     ╷
"""

def test_action_in_first_column():
    [glyph] = Parser().parse_program(action_in_first_column)
    [strand] = glyph["tokens"]
    assert strand["action"]["command"] == "multiplication_assignment"
    assert glyph["unused_actions"] == []


cut_by = """
 1 ╵╰─╮ ╰─╮
 2  ╴─╯ ╴─╯
 3  ╭─╮ ╭─╮
 5    │   │
 7  ╭─╯ ╭─╯
11  │   │
13  ╰─  ╰─
17{}╷
"""

@pytest.mark.parametrize("end_column, expected", [
    (5, ["Glyph 1, line 1: The strand goes past the end marker", "Glyph 1, line 1: The strand is outside",
         "Glyph 1, line 3: The strand goes past the end marker", "Glyph 1, line 3: The strand is outside"]),
    (7, ["Glyph 1, line 1: The strand is outside", "Glyph 1, line 3: The strand is outside"]),
    (8, ["Glyph 1, line 1: The strand goes past the end marker", "Glyph 1, line 3: The strand goes past the end marker"]),
    # what is left of the strands could be read here
    (9, ["Glyph 1, line 1: The strand goes past the end marker", "Glyph 1, line 3: The strand goes past the end marker"]),
    (10, []),
])
def test_strands_past_end_marker(end_column, expected):
    errors = _errors(cut_by.format(" " * (end_column - 2)))
    assert len(errors) == len(expected)
    for error, start in zip(errors, expected):
        assert str(error).startswith("SYNTAX ERROR: " + start)

def test_strand_between_glyphs():
    "One outside every glyph goes by the glyph to its left, even if another is nearer"
    program = """
 1 ╵╰─          ╰──  1 ╵╰─
 2     ╷             2     ╷
"""
    [error] = _errors(program)
    assert str(error) == "SYNTAX ERROR: Glyph 1, line 1: The strand is outside the glyph"

def test_strand_past_start_marker():
    [error] = _errors("""
 1    ╵╰─╮
 2     ╴─╯
 3   ───╮
 5      │
 7      ╵   ╷
""")
    assert "Glyph 1, line 3: The strand goes past the start marker" in str(error)

def test_text_outside_glyphs():
    "Comments are ignored, even with a few signs in them, but lines and strands are not"
    parser = Parser()
    errors = []
    parser.parse_program("""
a comment ─ with a sign   ─────
 1 ╵╰─╮
 2  ╴─╯
 3       ╷

     ╰──
""", errors)
    assert [str(e) for e in errors] == ["SYNTAX ERROR: Line 7 of the file: The strand is outside every glyph"]
    assert [str(w) for w in parser.warnings] == ["WARNING: Line 2 of the file: The line is outside every glyph, so it is ignored"]

def test_every_error_is_found():
    "One error does not hide others in the same glyph, or in others, or the warnings"
    program = """
 1 ╵╰──╮  ╰──╮     ╵╰─╮        ╵╰─╮
 2     ╰     ╰      ╴─╯         ╴─╯
 3                    ╭╴
 5                    │
 7           ╷     ╷  │   ╷        ╷
"""
    parser = Parser()
    errors = []
    glyphs = parser.parse_program(program.replace("     ╷  │", "        │"), errors)
    assert [e.glyph for e in errors] == [0, 0]
    assert [e.glyph for e in parser.warnings] == [1]
    assert [g["is_read"] for g in glyphs] == [False, True, True]
    assert [len(g["tokens"]) for g in glyphs] == [0, 1, 1]
    with pytest.raises(type(errors[0])) as raised:
        Parser().parse_program(program.replace("     ╷  │", "        │"))
    assert len(str(raised.value).splitlines()) == 2

def test_unread_line_is_a_warning():
    parser = Parser()
    parser.parse_program("""
 1 ╵╰─╮   ╭╮
 2  ╴─╯   ╰╯
 3          ╷
""")
    assert ["Glyph 1, line 1: The line is ignored" in str(w) for w in parser.warnings] == [True]
