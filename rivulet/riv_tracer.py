"""Traces the lines of a program as they are drawn, whether or not they can be read as strands.
site/editor.js in the debugger does the same, and must agree with this."""

# The sides of a character that each sign reaches
SIDES = {
    "─": ("left", "right"), "│": ("up", "down"),
    "╴": ("left",), "╶": ("right",), "╵": ("up",), "╷": ("down",),
    "╭": ("down", "right"), "╮": ("down", "left"), "╰": ("up", "right"), "╯": ("up", "left"),
    "┌": ("down", "right"), "┐": ("down", "left"), "└": ("up", "right"), "┘": ("up", "left"),
}
STEPS = {"up": (-1, 0), "down": (1, 0), "left": (0, -1), "right": (0, 1)}
OPPOSITE = {"up": "down", "down": "up", "left": "right", "right": "left"}
HALVES = "╴╶╵╷"
STRAIGHTS = "─│"


def trace_lines(program):
    """Returns every line in a program, in reading order of its first character

    program: the rows of the program, each a list of characters
    Each line is a sorted list of zero-based (row, column).
    """
    lines = []
    seen = set()
    for y, row in enumerate(program):
        for x, character in enumerate(row):
            if character in SIDES and (y, x) not in seen:
                line = _trace(program, (y, x))
                seen.update(line)
                lines.append(sorted(line))
    return lines


def _trace(program, start):
    found = {start}
    waiting = [start]
    while waiting:
        place = waiting.pop()
        for side in STEPS:
            following = _step(place, side)
            if following not in found and _is_joined(program, place, side):
                found.add(following)
                waiting.append(following)
    return found


def _step(place, side):
    return (place[0] + STEPS[side][0], place[1] + STEPS[side][1])


def _sign_at(program, place):
    "The sign at a place, or None if there isn't one"
    y, x = place
    if 0 <= y < len(program) and 0 <= x < len(program[y]) and program[y][x] in SIDES:
        return program[y][x]
    return None


def _is_joined(program, place, side):
    "Whether the sign at a place and the one next to it are part of the same line"
    here, there = _sign_at(program, place), _sign_at(program, _step(place, side))
    if not here or not there:
        return False
    back = OPPOSITE[side]
    if side in SIDES[here] and back in SIDES[there]:
        # In ──╶╮ the half line is the end of the first strand, not the start of the second
        if side in ("left", "right"):
            if here in HALVES and there not in STRAIGHTS and _ends_at(program, place):
                return False
            if there in HALVES and here not in STRAIGHTS and _ends_at(program, _step(place, side)):
                return False
        return True
    # A half line after a gap, which ends a reference
    if there in HALVES and here not in HALVES:
        return side in SIDES[here] and side in SIDES[there]
    if here in HALVES and there not in HALVES:
        return back in SIDES[there] and back in SIDES[here]
    return False


def _ends_at(program, place):
    "Whether a strand ends at a half line, with the gap between them"
    [side] = SIDES[_sign_at(program, place)]
    before = _sign_at(program, _step(place, OPPOSITE[side]))
    return before is not None and before not in HALVES and side in SIDES[before]
