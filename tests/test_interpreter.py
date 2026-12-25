# pylint: skip-file
"""
Test glyph full parsing
"""
import copy
import pytest
import re
from pathlib import Path
from rivulet.riv_interpreter import Interpreter
from rivulet.riv_exceptions import RivuletSyntaxError
from rivulet.riv_observer import Observer

def test_treeify_1_3_3():
    set_one = [
        {'level': 1},
        {'level': 3},
        {'level': 3},
    ]

    int = Interpreter()
    tree = int._Interpreter__treeify_glyphs(set_one, 1, [])
    assert len(tree) == 2
    assert isinstance(tree[1], list)
    assert len(tree[1]) == 1
    assert isinstance(tree[1][0], list)
    assert len(tree[1][0]) == 2

def test_treeify_1_3_2_2_3_3_1():
    set_one = [
        {'level': 1},
        {'level': 3},
        {'level': 2},
        {'level': 2},
        {'level': 3},
        {'level': 3},
        {'level': 1},
    ]

    int = Interpreter()
    tree = int._Interpreter__treeify_glyphs(set_one, 1, [])
    assert len(tree) == 3
    assert not isinstance(tree[0], list)
    assert isinstance(tree[1], list)
    assert not isinstance(tree[2], list)

    assert isinstance(tree[1][0], list)
    assert not isinstance(tree[1][1], list)
    assert not isinstance(tree[1][2], list)
    assert isinstance(tree[1][3], list)

    assert len(tree[1][0]) == 1
    assert len(tree[1][3]) == 2


two_strand_with_ref_left = """
1 ╵╰──╮
2   ╴─╯╶╮
3       ╰─ ╷
"""

def test_correct_ref_cells_second_strand_left():
    "Glyph with single val and single ref with ref left of val"
    int = Interpreter()
    st = None

    def callback(state):
        nonlocal st
        st = state

    int.interpret_program(str(two_strand_with_ref_left), False, None, callback)

    # val cell is not yet populated when copied to ref cell
    assert len(st) > 1
    assert st[1] == [0]
    assert st[2] == [3]

two_strand_with_ref_right = """
1 ╵   ╭──╯ 
2   ╴─╯╶╮
3       ╰─ ╷
"""

def test_correct_ref_cells_second_strand_right():
    "Glyph with single val and single ref with ref right of val"
    int = Interpreter()
    st = None

    def callback(state):
        nonlocal st
        st = state

    int.interpret_program(str(two_strand_with_ref_right), False, None, callback)

    # val cell is already populated when copied to ref cell
    assert len(st) > 1
    assert st[1] == [3]
    assert st[2] == [3]


one_ref_strand_alone = """
1 ╵ ╶╮ 
2  ╴─╯╷
"""

def test_single_ref_strand_no_vals():
    "Glyph with single val and single ref with ref right of val"
    int = Interpreter()
    st = None

    def callback(state):
        nonlocal st
        st = state

    int.interpret_program(str(one_ref_strand_alone), False, None, callback)

    # val cell is never populated
    assert len(st) > 0
    assert st[1] == [0]

mult_copies = """
 1 ╵    ╰─────╮╮╮╮╮
 2  ╵╵╵╵╵╰──╮ │││││
 3  │││││   ╰─│││││
 5  ││││╰─────╯││││
 7  │││╰───────╯│││
11  ││╰─────────╯││
13  │╰───────────╯│
17  ╰─────────────╯ ╷
"""

def test_copy_before_and_after():
    "Glyph that copies previous and post values"
    int = Interpreter()
    st = None

    def callback(state):
        nonlocal st
        st = state

    int.interpret_program(str(mult_copies), False, None, callback)

    # first cell should be zero, the others 7
    assert len(st) > 1
    assert st[1] == [0, 7, 7, 7, 7]

pop_append_basic = """
 1 ╵╰── ╰─╮╰──╮
 2   ─────╯   ╰────── ╷

 1 ╵ ╴──╮
 2     ╶╯
 3      ╭╴
 5      │
 7      │ 
11      │ ╷
"""

def test_pop_append_basic():
    "Basic pop/append action"
    int = Interpreter()
    st = []
    iteration = 0

    def callback(state):
        nonlocal st
        nonlocal iteration
        iteration += 1
        st.append(state)

    int.interpret_program(str(pop_append_basic), False, None, callback)

    # first iteration, data is loaded
    assert st[0][1] == [2, -9, 14]

    # second time, the 2 should be moved from list1 to list2
    assert st[1][1] == [-9, 14]
    assert st[1][2] == [2]

pop_append_list2list = """
 1 ╵╰───╮
 2    ╴─╯
 3  ╭╴
 5  │
 7  │
11  │
13  ╷       ╷
"""

pop_append_same_list = """
 1 ╵  ╭──╮
 2  ╰─╯  ╷
 3  ╭╴
 5  │
 7  │
11  │
13  ╷       ╷
"""

def _final_state(program, start_state=None):
    states = []
    Interpreter().interpret_program(program, False, start_state, states.append)
    return states[-1]

def test_pop_append_list2list():
    "The whole of list2 moves to list1, in order"
    state = _final_state(pop_append_list2list, [4, 5, 6])
    assert state[1] == [4, 5, 6]
    assert state[2] == []

def test_pop_append_list2list_empty_source():
    "An empty list has nothing to move"
    state = _final_state(pop_append_list2list)
    assert state[1] == []
    assert state[2] == []

def test_pop_append_list2list_same_list():
    "A list moved to itself keeps its cells"
    assert _final_state(pop_append_same_list, [4, 5])[2] == [4, 5]

@pytest.mark.parametrize("ending", ["╷ ", "╰─"]) # list2list, list
def test_pop_append_value_strand(ending):
    "A value strand has no cell to pop"
    program = pop_append_list2list.replace("╴─╯", " ─╯").replace("13  ╷ ", f"13  {ending}")
    with pytest.raises(RivuletSyntaxError, match="needs a reference strand"):
        _final_state(program)

list2list_value = """
 1 ╵╰──
 2
 3  ╭╴
 5  │
 7  │
11  ╷  ╷
"""

def test_list2list_value_strand():
    "A value strand has no list to read from, whichever the command"
    with pytest.raises(RivuletSyntaxError, match="list to list action needs a reference strand"):
        _final_state(list2list_value)

negative_three_list = """
 1 ╵    ╰──
 2  ──╮
 3    │ ╭╴
 5    │ │
 7    ╰─╯ ╷
"""

def test_negative_three_only_applies_to_lists():
    "-3 adds to each cell of a list, and has no reading for a single cell"
    assert _final_state(negative_three_list)[1] == [2]
    with pytest.raises(RivuletSyntaxError, match="Command -3 only applies to lists"):
        _final_state(negative_three_list.replace("──╮", ""))

@pytest.mark.parametrize("number, is_prime", [(-2, 0), (0, 0), (1, 0), (2, 1), (3, 1), (4, 0), (5, 1), (9, 0), (11, 1), (15, 0), (23, 1)])
def test_prime_tester(number, is_prime):
    "Prime tester example"
    program = Path(__file__).parent.parent / "programs" / "primeTester.riv"
    assert _final_state(program.read_text(encoding="utf-8"), [number])[1] == [is_prime]

fibonacci1 = """
 1 ╵──╮───╮╭─    ╵╵╭────────╮
 2  ╰─╯╰──╯│       ╰─╶ ╶╮╶╮╶╯
 3 ╰─────╮ │      ╭─────╯ ╰─────╮
 5       ╰─╯ ╷    ╰───       ───╯╷

 1 ╵╵─╮  ╭─╮     ╭──       ╵╵╰─╮  ──╮──╮
 2    ╰─╮│ ╰─╯ ╵╵╰─╯╶╮       ╴─╯  ╭─╯╭─╯
 3    ╰─╯╰─ ╰──╯╰────╯       ╭╴ ╵╶╯ ╶╯╶╮
 5      ╭─╮ ╭╴               │  ╰──────╯
 7      │ │ │                ╰─╮       ╭─╮ 
11    │ │ ╰─╯                  │     │   │
13    ╰─╯            ╷         ╰──── ╰───╯╷

 1 ╵╵ ╭──  ──╮  ╭─╮         ╵╰─╮╰─╮
 2    ╰─╮  ╭─╯╭─╯ │          ╴─╯╴─╯
 3     ╶╯╵╶╯  │ ╷╶╯          ╭─╮╭─╮
 5   ╭─╮ ╰────╯ │   ╭─╮        │  │
 7   │ ╰────╮ ╭─╯ ╭╴│ │      ╭─╯╭─╯
11   ╰────╮ │ │ │ │ │ │      │  │
13   ╭────╯ │ │ ╰─╯ │ ╷      ╰─ ╰─╷
17   ╰────╮ │ ╰─────╯ │  
19        │ ╰─────────╯╷
"""

def test_fibonacci():
    "Complete fibonacci example, first version"
    int = Interpreter()
    st = None

    def callback(state):
        nonlocal st
        st = state

    int.interpret_program(str(fibonacci1), False, None, callback)

    # val cell is never populated
    assert len(st) > 0
    assert st[1] == [0, 1, 1, 2, 3, 5, 8, 13, 21]

list2list_basic = """
 1 ╵                    ╶╮
 2  ╵╰──╮                │
 3  │   ╰────            │
 5  │  ╭────╮╭────╮╭───╮ │
 7  │  ╷╶╮╵╶╯╷╶╮╵╶╯╷╶╮╶╯ ╷
11  │╭───╯╰────╯╰────╯   ╭╴
13  │╷ ╶╮              ╵ │
17  ╰───╯              │ │ 
19                     ╰─╯ ╷
"""
def test_list2list_basic():
    "Basic list to list action"
    int = Interpreter()
    st = []

    def callback(state):
        nonlocal st
        st = state

    int.interpret_program(str(list2list_basic), False, None,callback)

    # first iteration, data is loaded
    assert st[1] == [16, 16, 16, 16, 16, 16]

cell_to_list1 = """
 1 ╵  ╶╮  ╶╮  ╶╮  ╶╮  ╶╮       
 2     ╰── ╰── ╰── ╰── │
 3  ╭── ╭──────────────╯
 5  │ ╭─╯              ╭╴
 7  │ ╷    ╶╮       ─╮ │
11  │   ╭───╯        │ │
13  │   ╷ ╶╮         ╰─╯
17  ╰──────╯            ╷
"""
def test_cell_to_list1():
    "Horizontal bar at end of action to invoke cell assigned to list"
    int = Interpreter()
    st = []

    def callback(state):
        nonlocal st
        st = state

    int.interpret_program(str(cell_to_list1), False, None, callback)

    assert st[1] == [-96, -96, -96, -96, -96]

if_cell1_neg = """
 1 ╵╰──╮
 2    ─╯╷

 1 ╵╵ ╰─
 2   ╭─╮ ╭─╮ ╷
 3   │ │ │ │ │
 5   │ │ ╷ ╰─╯
 7     ╰─╯   ╷
"""
def test_if_cell1_neg():
    "cell test: rollback succeeds and list1 returned to previous state"
    int = Interpreter()
    st = []

    def callback(state):
        nonlocal st
        st = state

    int.interpret_program(str(if_cell1_neg), False, None, callback)

    # reverted to previous state
    assert st[1] == [0]

if_cell1_pos = """
 1 ╵╰──╮
 2    ─╯ ╰──╷

 1 ╵╵ ╰─
 2   ╭─╮ ╭─╮ ╷
 3   │ │ │ │ │
 5   │ │ ╷ ╰─╯
 7     ╰─╯   ╷
"""
def test_if_cell1_pos():
    "cell test: no rollback and list1 maintains positive value"
    int = Interpreter()
    st = []

    def callback(state):
        nonlocal st
        st = state

    int.interpret_program(str(if_cell1_pos), False, None, callback)

    # continues to hold positive value
    assert st[1] == [1]

if_list1_neg = """
 1 ╵╰──╮
 2    ─╯╷

 1 ╵╵ ╰─
 2   ╭─╮ ╭─╮ ╷
 3   │ │ │ │ │
 5   │ │ ╷ ╰─╯
 7  ─╯ ╰─╯   ╷
"""
def test_if_list1_neg():
    "list test: rolls back and list1 returned to previous state"
    int = Interpreter()
    st = []

    def callback(state):
        nonlocal st
        st = state

    int.interpret_program(str(if_list1_neg), False, None, callback)

    # reverted to previous state
    assert st[1] == [0]

if_list1_pos = """
 1 ╵╰──╮
 2    ─╯ ╰─ ╷

 1 ╵╵ ╰─
 2   ╭─╮ ╭─╮ ╷
 3   │ │ │ │ │
 5   │ │ ╷ ╰─╯
 7  ─╯ ╰─╯   ╷
"""
def test_if_list1_pos():
    "list test: no rollback and list1 maintains positive value"
    int = Interpreter()
    st = []

    def callback(state):
        nonlocal st
        st = state

    int.interpret_program(str(if_list1_pos), False, None, callback)

    # maintains positive value
    assert st[1] == [1]

if_list2_zeroes_neg = """
 1 ╵╰──╮ ──┐ ──┐
 2    ─╯ ╰─╯ ╰─╯╷

 1 ╵╵ ╰─
 2   ╭─╮ ╭─╮ ╷
 3   │ │ │ │ │
 5   │ │ ╷ ╰─╯
 7  ─╯ ╰─╯   ╷
"""
def test_if_list2_zeroes_neg():
    "multiple zeroes in list test: rolls back"
    int = Interpreter()
    st = []

    def callback(state):
        nonlocal st
        st = state

    int.interpret_program(str(if_list2_zeroes_neg), False, None, callback)

    # reverted to previous state
    assert st[1] == [0]

if_list2_zero_and_negative_neg = """
 1 ╵╰──╮ ──┐ ───┐
 2    ─╯ ╰─╯  ╰─╯╷

 1 ╵╵ ╰─
 2   ╭─╮ ╭─╮ ╷
 3   │ │ │ │ │
 5   │ │ ╷ ╰─╯
 7  ─╯ ╰─╯   ╷
"""
def test_if_list2_zero_and_negative_neg():
    "zero and negative in list test: rolls back"
    int = Interpreter()
    st = []

    def callback(state):
        nonlocal st
        st = state

    int.interpret_program(str(if_list2_zero_and_negative_neg), False, None, callback)

    # reverted to previous state
    assert st[1] == [0]

if_list2_zero_and_positive = """
 1 ╵╰──╮ ──┐ ─┐
 2    ─╯ ╰─╯╰─╯╷

 1 ╵╵ ╰─
 2   ╭─╮ ╭─╮ ╷
 3   │ │ │ │ │
 5   │ │ ╷ ╰─╯
 7  ─╯ ╰─╯   ╷
"""
def test_if_list2_zero_and_pos():
    "positive and zero in list test: succeeds"
    int = Interpreter()
    st = []

    def callback(state):
        nonlocal st
        st = state

    int.interpret_program(str(if_list2_zero_and_positive), False, None, callback)

    # reverted to previous state
    assert st[1] == [1]

if_list2_pos_and_neg_rollback = """
 1 ╵╰──╮  ─┐ ───┐
 2    ─╯ ╰─╯  ╰─╯╷

 1 ╵╵ ╰─
 2   ╭─╮ ╭─╮ ╷
 3   │ │ │ │ │
 5   │ │ ╷ ╰─╯
 7  ─╯ ╰─╯   ╷
"""
def test_if_list2_pos_and_neg_rollback():
    "positive and negative in list test: rolls back"
    int = Interpreter()
    st = []

    def callback(state):
        nonlocal st
        st = state

    int.interpret_program(str(if_list2_pos_and_neg_rollback), False, None, callback)

    # reverted to previous state
    assert st[1] == [0]

list2list_source_longer_than_target = """
 ╵ ╮─╮╮    ╵
   ╰─╯╰─ ╷  ╰─╮ ╮  ╮  ─╮
              ╰─╰──╰───╯ ╷
    
 ╵ ╰─╮
   ╴─╯
   ╭
   │ ╵
   │ │
   ╰─╯ ╷
"""
def test_list2list_source_longer_than_target():
    "List2List: Source list longer than target list"
    int = Interpreter()
    st = []

    def callback(state):
        nonlocal st
        st = state

    int.interpret_program(str(list2list_source_longer_than_target), False, None, callback)

    # first iteration, data is loaded
    assert st[1] == [5, 6, 7]
    assert st[2] == [5, 6, 7]

list2list_source_shorter_than_target = """
 ╵ ╮─╮╮╰─╮ ╮    ╵
   ╰─╯╰─ ╰─╰──╷  ╰─╮ ╮  ╮  ─╮
                   ╰─╰──╰───╯ ╷
    
 ╵ ╰─╮
   ╴─╯
   ╭
   │ ╵
   │ │
   ╰─╯ ╷
"""
def test_list2list_source_shorter_than_target():
    "List2List: Source list shorter than target list, should not crash"
    int = Interpreter()
    st = []

    def callback(state):
        nonlocal st
        st = state

    int.interpret_program(str(list2list_source_shorter_than_target), False, None, callback)

    # first iteration, data is loaded
    assert st[1] == [5, 6, 7, 4]
    assert st[2] == [5, 6, 7]

hello_world = """
 1 ╵  ╶╮╰─╮╶╮╭╯╰─╮╭╯╭╯╰─╮╰─╮╭─╯   ╶╮╭╯ 
 2     │  │ ││   ││ ╰─╮ ╰─╮││      ││
 3  ╭──╯  │ ││   ││   │   ││╰────╮ ││
 5  │╭────╯ │╰──╮│╰──╮╰──╮│╰──╮  │ ││
 7  ││      ╰──╮││   │   ││╭──╯  │ ││
11  │╰──────── │││   ╰── │││ ╭───╯ │╰───
13  ╰────── ╭──╯│╰────── │││ ╰────╮│ 
17   ╭──────╯   ╰─────╮╭─╯│╰───── │╰────
19   ╰──────────     ─╯│  ╰────   │  
23                     ╰────      ╰──   ╷
"""
def test_text_output_hello_world(capsys):
    "Output fractfloating point: 2 1.5 1"
    int = Interpreter()

    int.output = Interpreter.OutputOption.unicode
    int.interpret_program(str(hello_world), False)
    captured = capsys.readouterr()

    assert captured.out.strip() == "HELLO WORLD!"

output_floating_point_1 = """
 1 ╵ ╰─ ╰─╮ ╰─ ╵ ╰─ ╮
 2        ╰─  ╷     ╰─│
                    ╭─╯╷
"""
def test_output_floating_point_1(capsys):
    "Output fractfloating point: 2 1.5 1"
    int = Interpreter()

    int.output = Interpreter.OutputOption.numeric
    int.interpret_program(str(output_floating_point_1), False)
    captured = capsys.readouterr()

    assert captured.out.strip() == "2 1.5 1"

output_floating_point_2 = """
 1 ╵ ╰─ ╰─╮ ╰─ 
 2        ╰─  ╷

 1 ╵ ╰──────  
 2     │    ╰─│
 3   ╭─╯    ╭─╯╷
"""
def test_output_floating_point_2(capsys):
    "Output fractfloating point: 2 1.5 1"
    int = Interpreter()

    int.output = Interpreter.OutputOption.numeric
    int.interpret_program(str(output_floating_point_2), False)
    captured = capsys.readouterr()

    # assert captured.out.strip() == "0.16666666666666666 3 1"
    pattern = re.compile(r"0.1(6+) 3 1$")
    # Should match empty string and any string of only 6s
    assert pattern.fullmatch(captured.out.strip())

output_floating_point_3 = """
 1 ╵ ╰─ ╰─╮ ╰─ ╵ ╰─ ╮    ╵ ╮
 2        ╰─  ╷     ╰─│    ╰─│
 3                  ╭─╯╷   ╭─╯╷
"""
def test_output_floating_point_3(capsys):
    "Output should be whole number, even if arrived at by division"
    int = Interpreter()

    int.output = Interpreter.OutputOption.numeric
    int.interpret_program(str(output_floating_point_3), False)
    captured = capsys.readouterr()

    assert captured.out.strip() == "1 1.5 1"


double_hooked = """
 1  ╶╮
 2 ╰─│
 3 ╭─╯╷
"""
def test_error_for_double_hooked():
    "starts and ends with a hook"
    int = Interpreter()
    e = ""

    int.output = Interpreter.OutputOption.numeric
    try:
        int.interpret_program(str(double_hooked), False)
    except RivuletSyntaxError as err:
        e = str(err)

    assert "The end marker has no corresponding start marker" in e

list2list_append_action = """
 1 ╵╰─ ╰── ╰───
 2  ╰────      ╷

 1 ╵  ╭─╶
 2  ╰─┘   
 3  ╭╴
 5  │
 7  ╷    ╷
"""
def test_list2list_append_action(capsys):
    "append (action1) for list2list should append the entire reflist"
    int = Interpreter()
    st = []

    def callback(state):
        nonlocal st
        st = state

    int.interpret_program(str(list2list_append_action), False, None, callback)

    # all of list1 should be appended to list2
    assert st[2] == [8, 1, 2, 3]

# The end of the top question strand picks the test:
# a vertical break is > 0, a horizontal break is != 0

if_cell2_negative_positive_test = """
 1 ╵╰──╮ ───┐
 2    ─╯  ╰─╯╷

 1 ╵╵ ╰─
 2   ╭─╮ ╭─╮ ╷
 3   │ │ │ │ │
 5   │ │ ╷ ╰─╯
 7     ╰─╯   ╷
"""
def test_if_cell2_negative_positive_test():
    "negative cell, > 0 test (vertical break): rolls back"
    int = Interpreter()
    st = []

    def callback(state):
        nonlocal st
        st = state

    int.interpret_program(str(if_cell2_negative_positive_test), False, None, callback)

    assert st[2] == [-1]
    # reverted to previous state
    assert st[1] == [0]

if_cell2_negative_nonzero_test = """
 1 ╵╰──╮ ───┐
 2    ─╯  ╰─╯╷

 1 ╵╵ ╰─
 2         ╷
 3         │
 5     ╭───╯
 7     ╰─╶───╮
11           │  ╷
"""
def test_if_cell2_negative_nonzero_test():
    "negative cell, != 0 test (horizontal break, going right): succeeds"
    int = Interpreter()
    st = []

    def callback(state):
        nonlocal st
        st = state

    int.interpret_program(str(if_cell2_negative_nonzero_test), False, None, callback)

    assert st[2] == [-1]
    # no rollback
    assert st[1] == [1]

if_cell2_negative_nonzero_test_left = """
 1 ╵╰──╮ ───┐
 2    ─╯  ╰─╯╷

 1 ╵╵ ╰─
 2         ╷
 3         │
 5    ╭──╴─╯
 7    │       ╷
"""
def test_if_cell2_negative_nonzero_test_left():
    "negative cell, != 0 test (horizontal break, going left): succeeds"
    int = Interpreter()
    st = []

    def callback(state):
        nonlocal st
        st = state

    int.interpret_program(str(if_cell2_negative_nonzero_test_left), False, None, callback)

    assert st[2] == [-1]
    # no rollback
    assert st[1] == [1]

if_cell2_zero_nonzero_test = """
 1 ╵╰──╮ ──┐ ──┐
 2    ─╯ ╰─╯ ╰─╯╷

 1 ╵╵ ╰─
 2         ╷
 3         │
 5     ╭───╯
 7     ╰─╶───╮
11           │  ╷
"""
def test_if_cell2_zero_nonzero_test():
    "zero cell, != 0 test (horizontal break): rolls back"
    int = Interpreter()
    st = []

    def callback(state):
        nonlocal st
        st = state

    int.interpret_program(str(if_cell2_zero_nonzero_test), False, None, callback)

    assert st[2] == [0, 0]
    # reverted to previous state
    assert st[1] == [0]

if_list2_pos_and_neg_nonzero_test = """
 1 ╵╰──╮  ─┐ ───┐
 2    ─╯ ╰─╯  ╰─╯╷

 1 ╵╵ ╰─
 2         ╷
 3         │
 5     ╭───╯
 7     ╰─╶────
11              ╷
"""
def test_if_list2_pos_and_neg_nonzero_test():
    "positive and negative in list, != 0 test (horizontal break): succeeds"
    int = Interpreter()
    st = []

    def callback(state):
        nonlocal st
        st = state

    int.interpret_program(str(if_list2_pos_and_neg_nonzero_test), False, None, callback)

    assert st[2] == [1, -1]
    # no rollback
    assert st[1] == [1]

if_list2_zeroes_nonzero_test = """
 1 ╵╰──╮ ──┐ ──┐
 2    ─╯ ╰─╯ ╰─╯╷

 1 ╵╵ ╰─
 2         ╷
 3         │
 5     ╭───╯
 7     ╰─╶────
11              ╷
"""
def test_if_list2_zeroes_nonzero_test():
    "all zeroes in list, != 0 test (horizontal break): rolls back"
    int = Interpreter()
    st = []

    def callback(state):
        nonlocal st
        st = state

    int.interpret_program(str(if_list2_zeroes_nonzero_test), False, None, callback)

    assert st[2] == [0, 0]
    # reverted to previous state
    assert st[1] == [0]


class RecordingObserver(Observer):
    "Writes down what it is told, with the state as it was then"
    def __init__(self):
        self.events = []

    def block_started(self, block, is_repeat):
        self.events.append(("block started", is_repeat))

    def block_ended(self, block, is_repeat):
        self.events.append(("block ended", is_repeat))

    def strand_started(self, glyph, token):
        self.events.append(("strand started", token["id"]))

    def strand_ended(self, glyph, token, state, succeeds):
        self.events.append(("strand ended", token["id"], succeeds, copy.deepcopy(state)))

    def rolled_back(self, glyph, state):
        self.events.append(("rolled back", glyph["id"], copy.deepcopy(state)))

def _observe(program):
    "What an observer is told, and the state that the program ends with"
    observer = RecordingObserver()
    states = []
    Interpreter().interpret_program(program, False, None, states.append, observer)
    return observer.events, states[-1]

def test_long_loop():
    "A loop that repeats more often than Python can recurse"
    class Impatient(RecordingObserver):
        def block_started(self, block, is_repeat):
            super().block_started(block, is_repeat)
            if len(self.events) > 50_000:
                raise StopIteration

    observer = Impatient()
    with pytest.raises(StopIteration):
        Interpreter().interpret_program(endless_loop, False, None, lambda state: None, observer)
    assert observer.events.count(("block started", True)) > 5_000

endless_loop = """
 1 ╵ ╷ ╰───
 2   ╰─╮
 3     ╷
 5     │       ╷
"""

def test_observer_rollback():
    "A question that fails is answered in the state it tests, which is then undone"
    events, final_state = _observe(if_list2_zeroes_nonzero_test)

    answer = next(e for e in events if e[0] == "strand ended" and e[2] is not None)
    assert answer[2] is False

    # the inner block starts and ends inside the program's own
    blocks = [e for e in events if e[0].startswith("block")]
    assert blocks == [("block started", False), ("block started", False), ("block ended", False), ("block ended", False)]

    rollback = events.index(("rolled back", 1, final_state))
    assert events[rollback - 1] == answer
    assert events[rollback + 1] == ("block ended", False)

def test_observer_loop():
    "Every repeat of a loop starts and ends, and only the last is rolled back"
    events, final_state = _observe(fibonacci1)

    answers = [e[2] for e in events if e[0] == "strand ended" and e[2] is not None]
    assert answers == [True] * (len(answers) - 1) + [False]
    assert events.count(("block started", True)) == len(answers) - 1
    assert events.count(("block ended", True)) == len(answers) - 1
    assert len([e for e in events if e[0] == "rolled back"]) == 1

    # each strand ends before another starts
    strands = [e for e in events if e[0].startswith("strand")]
    for started, ended in zip(strands[::2], strands[1::2]):
        assert (started[0], ended[0]) == ("strand started", "strand ended")
        assert started[1] == ended[1]

    last = [e for e in events if e[0] in ("strand ended", "rolled back")][-1]
    assert last[-1] == final_state
