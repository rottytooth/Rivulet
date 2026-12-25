# pylint: skip-file
"""
Test pseudo-code for individual strands
"""
from pathlib import Path
import pytest
from rivulet.riv_parser import Parser
from rivulet.riv_python_transpiler import PythonTranspiler

PROGRAMS = Path(__file__).parent.parent / "programs"


def _pseudo(name, glyph):
    glyphs = Parser().parse_program((PROGRAMS / name).read_text(encoding="utf-8"))
    return [PythonTranspiler().strand_pseudo(t) for t in glyphs[glyph]["tokens"]]


def test_data_ref_and_action_strands():
    assert _pseudo("fibonacci1.riv", 2) == [
        "list3[0] += 0",
        "list3[1] = list2[1]",
        "list2[0] += 0",
        "list2[1] += 0",
        "list2[2] += list2[1]",
    ]


def test_question_strand():
    assert _pseudo("fibonacci1.riv", 4)[-1] == "block_type = while\nif [3, 2] <= 0: roll back"


@pytest.mark.parametrize("path", sorted(PROGRAMS.glob("*.riv")), ids=lambda p: p.stem)
def test_glyph_is_made_of_its_strands(path):
    transpiler = PythonTranspiler()
    for glyph in Parser().parse_program(path.read_text(encoding="utf-8")):
        strands = [transpiler.strand_pseudo(t) for t in glyph["tokens"]]
        assert all(strands)
        assert transpiler.glyph_pseudo(glyph) == "\n".join([f"level: {glyph['level']}"] + strands) + "\n"


def _command(command, action_subtype, subtype="ref"):
    token = {
        "type": "data", "list": 1, "assign_to_cell": 1, "subtype": subtype, "value": 2,
        "action": {"command": command, "subtype": action_subtype}
    }
    if subtype == "ref":
        token["ref_cell"] = [2, 0]
    return PythonTranspiler().strand_pseudo(token)


@pytest.mark.parametrize("command, operator", [
    ("overwrite", "="),
    ("addition_assignment", "+="),
    ("subtraction_assignment", "-="),
    ("reverse_subtraction_assignment", "rev -="),
    ("multiplication_assignment", "*="),
    ("division_assignment", "/="),
    ("reverse_division_assignment", "rev /="),
    ("exponent_assignment", "^="),
    ("root_assignment", "root="),
    ("mod_assignment", "%="),
    ("reverse_mod_assignment", "rev %="),
])
def test_assignment_commands(command, operator):
    assert _command(command, "element", "value") == f"list1[1] {operator} 2"
    assert _command(command, "element") == f"list1[1] {operator} list2[0]"
    assert _command(command, "list") == f"list1 {operator} list2[0]"
    assert _command(command, "list2list") == f"list1 {operator} list2"


def test_commands_that_add_or_remove_cells():
    assert _command("insert", "element", "value") == "list1 before cell 1 insert 2"
    assert _command("pop", "element") == "list1[1] += pop list2[0]"
    assert _command("pop", "element", "value") == "list1[1] += 2"
    assert _command("append", "list", "value") == "list1 append 2"
    assert _command("append", "list") == "list1 append list2[0]"
    assert _command("append", "list2list") == "list1 append list2"
    assert _command("pop_and_append", "list") == "list1 pop/appends list2[0]"
    assert _command("pop_and_append", "list2list") == "list1 pop/appends list2"
