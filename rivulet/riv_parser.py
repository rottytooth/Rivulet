import copy
import json
import math
import rivulet
from contextlib import contextmanager
from pathlib import Path
from rivulet.riv_exceptions import InternalError, RivuletError, RivuletSyntaxError, RivuletWarning
from rivulet.riv_tracer import trace_lines
# pylint: disable=locally-disabled, fixme, line-too-long


def _chars_in_list(list1, list2):
    retset = []
    for val in list1:
        retset += [i for i in range(len(list2)) if list2[i] == val]
    return retset

@contextmanager
def _errors_at(strand):
    "Give errors raised within the position of a strand, unless they already have one"
    try:
        yield
    except RivuletError as e:
        if e.position is None:
            e.position = (strand["y"], strand["x"])
            e.strand_type = strand["type"]
        raise

OPPOSITE_DIR = {
    "up": "down",
    "down": "up",
    "right": "left",
    "left": "right"
}

class Parser:
    "Parser for the Rivulet esolang"

    def __init__(self):
        here = Path(rivulet.__path__[0])
        with open(here / '_lexicon.json', encoding='utf-8') as lex:
            self.lexicon = json.load(lex)
        with open(here / '_commands.json', encoding='utf-8') as cmds:
            self.command_map = json.load(cmds)

        # convert all directions to lists (some are just strings)
        for s in self.lexicon:
            for r in s["readings"]:
                if not isinstance(r["dir"], list):
                    r["dir"] = [r["dir"]]

        self.primes = []
        self.warnings = [] # RivuletWarnings about the program last parsed


    def get_symbol_by_name(self, name:str):
        "Returns symbol representation and readings for a given name"
        retlist = []

        for ltr in self.lexicon:
            if ltr["name"] == name:
                retlist += ltr["symbol"]

        return retlist


    def __get_neighbor(self, x, y, dirtn, glyph, include_coords=False):
        if dirtn == "up" and y > 0:
            if include_coords:
                return {"symbol": glyph[y-1][x], "x": x, "y": y-1}
            return glyph[y-1][x]
        elif dirtn == "left" and x > 0:
            if include_coords:
                return {"symbol": glyph[y][x-1], "x": x-1, "y": y}
            return glyph[y][x-1]
        elif dirtn == "down" and y < len(glyph)-1:
            if include_coords:
                return {"symbol": glyph[y+1][x], "x": x, "y": y+1}
            return glyph[y+1][x]
        elif dirtn == "right" and x < len(glyph[y])-1:
            # this assumes the glyph is a perfect rect
            if include_coords:
                return {"symbol": glyph[y][x+1], "x": x+1, "y": y}
            return glyph[y][x+1]
        return None


    def __find_successful_matches(self, x, y, glyph, readings):
        "Find directions where there is a continuing character on the other side of a sign"

        successful_matches = []

        # assuming only one reading of this kind
        reading = [r for r in readings \
                if r["pos"] == "corner" \
                or r["pos"] == "continue" \
                or r["type"] == "question_marker"]

        if not reading:
            return None

        for direction in reading[0]["dir"]:
            neighbor = self.__get_neighbor(x, y, direction, glyph)
            if not neighbor:
                continue

            # all neighbor's readings
            nbr_reads = [l["readings"] for l in self.lexicon if neighbor in l["symbol"]]
            if not nbr_reads or (glyph[y][x] == neighbor and (neighbor == "╷" or neighbor == "╵")):
                continue

            # we ignore pre_start as it is decorative and adds no value
            # NOTE: a pre_start may become required for left/right hooks
            # as the language develops (need to see how much it affects
            # aesthetics in specific cases)
            if any(n for n in nbr_reads[0] if OPPOSITE_DIR[direction] in n["dir"] and n["pos"] != "pre_start"):
                successful_matches.append(direction)

        return successful_matches


    def __check_is_start(self, x, y, glyph):

        symbol = [l for l in self.lexicon if glyph[y][x] in l["symbol"]]

        # symbol has no reading, ignore
        if not symbol or len(symbol) == 0:
            return None

        readings = [s["readings"] for s in symbol][0]

        # symbol has no starts, ignore
        if not any(r["pos"] == "start" for r in readings):
            return None

        successful_matches = self.__find_successful_matches(x, y, glyph, readings)

        if len(successful_matches) != 1:
            return None

        # the reading compatible with the direction of the strand
        reading_for_match = [r for r in readings \
            if r["pos"] == "start" \
            and r["dir"] == [successful_matches[0]]]

        if len(reading_for_match) != 1:
            raise InternalError(f"{len(reading_for_match)} dirs in a start where 1 was expected")

        return {
            "symbol": symbol[0]["symbol"],
            "name": symbol[0]["name"],
            "x": x,
            "y": y,
            "dir": successful_matches[0],
            "pos": "start",
            "type": reading_for_match[0]["type"],
            "action": None,
            "value": None,
            "vert_value": None,
            "subtype": None
        }


    def __find_strand_starts(self, glyph):
        starts = []
        for y in enumerate(glyph):
            for x in enumerate(glyph[y[0]]):
                token = self.__check_is_start(x[0], y[0], glyph)
                if token:
                    starts.append(token)
        return starts


    def __interpret_strand(self, glyph, prev, start):
        """Recursively follow the data strand to determine build out its value and determine its subtype (value vs ref if data strand etc). 
        
        Parameters:
            glyph: the glyph matrix
            prev: the current step's data (it will advance to the next step)
            start: the start of the strand
        This will modify the start object in place.
        """
        # At the beginning of a strand, prev is the hook which begins it (and never has any other reading).
        # We already know the direction prev is pointing, so we can look for the next character in that direction and mark as curr.
        curr = self.__get_neighbor(prev["x"], prev["y"], prev["dir"], glyph, include_coords=True)

        if "cells" not in start:
            start["cells"] = []

        start["cells"].append(curr)

        # next_dir is the direction curr continues onto its following character
        next_dir = False

        # symbol is the metadata, pulled from the lexicon, for curr's character
        if curr == None:
            raise RivuletSyntaxError(f"The strand stops at a corner on line {self.primes[prev['y']]}. It must end on a straight line or a location marker")
        symbol = [l for l in self.lexicon if curr['symbol'] in l['symbol']]

        if not symbol or len(symbol) == 0:
            if curr['symbol'] == ' ':
                raise RivuletSyntaxError(f"The strand stops at a corner on line {self.primes[prev['y']]}. It must end on a straight line or a location marker")
            raise RivuletSyntaxError(f"The strand runs into {curr['symbol']} on line {self.primes[curr['y']]}, which is not a Rivulet sign")
        if len(symbol) > 1:
            raise InternalError(f"More than one symbol found for {curr['symbol']}")

        # possible interpretations of the character
        readings = {}
        for r in [s['readings'] for s in symbol][0]:
            readings[r["pos"]] = r

        if "continue" in readings or "corner" in readings:
            # if it's for the matching direction
            if OPPOSITE_DIR[prev['dir']] in r['dir']:
                # remove entries from r['dir'] matching opposite of start['dir']
                next_dir = set(r['dir']) - set([OPPOSITE_DIR[prev['dir']]])
                if len(next_dir) != 1:
                    raise InternalError("More than one direction in next step")
                next_dir = next_dir.pop()

        # if it is moving left/right with a continue, add to value
        if "continue" in readings and next_dir:

            if not start["value"]:
                start["value"] = 0
            if not start["vert_value"]:
                start["vert_value"] = 0

            # if it's straight and left or right, we add or subtract the prime
            if next_dir == 'right':
                start['value'] += self.primes[curr["y"]]
            elif next_dir == 'left':
                start['value'] -= self.primes[curr["y"]]

            # if it's up or down, we add or subtract the prime relative to the start of this strand
            if next_dir == 'down':
                start['vert_value'] += self.primes[abs(math.floor((start["x"] - curr["x"])/2))]
            elif next_dir == 'up':
                start['vert_value'] -= self.primes[abs(math.floor((start["x"] - curr["x"])/2))]

        # TEST FOR END
        # a loc_marker is also an end, but only if it's pointing in the opposite direction of the previous character
        if "end" in readings or "loc_marker" in readings:
            if next_dir:
                # does the strand end here
                following = [i for i in self.lexicon if self.__get_neighbor(curr['x'], curr['y'], next_dir, glyph) in i['symbol']]

                # there should only be one
                if following:
                    following = following[0]
                else:
                    following = None

            # if it's possible this is also a continue, we need to check if the next step has a continuation or if this is really the end
            # NOTE: We can't end on a corner or it would be a "hook" to start a strand (no strand can have a hook on both sides)
            has_connecting_sign = (next_dir and following and OPPOSITE_DIR[next_dir] in [x for xs in [r["dir"] for r in following["readings"]]for x in xs])

            if not next_dir \
                or not following \
                or not ("continue" in readings and has_connecting_sign):

                # WE ARE AT THE END of the strand
                self.__mark_end(start, curr, next_dir, prev, readings)
                return

        # if it continues, load the next character
        if ("continue" in readings or "corner" in readings) and next_dir:
            curr["dir"] = next_dir
            self.__interpret_strand(glyph, curr, start)
            return

        raise RivuletSyntaxError(f"The strand can't be read past the {curr['symbol']} on line {self.primes[curr['y']]}")


    def __mark_end(self, start, curr, next_dir, prev, readings):
        "Determine what kind of strand we have and null out anything irrelevant to its reading"

        if start["type"] == "question_marker":
            start['end_x'] = curr['x']
            start['end_y'] = curr['y']
            start['value'] = None
            start['vert_value'] = None

        # if it's a value strand, we need to mark it as such
        # check if the loc_marker reading has the right direction
        elif "loc_marker" in readings and \
            OPPOSITE_DIR[prev['dir']] in readings["loc_marker"]['dir']:

            # REF or LIST2LIST:

            start['value'] = None
            start['end_x'] = curr['x']
            start['end_y'] = curr['y']
            if start['type'] == "data":
                start["vert_value"] = None
                start['subtype'] = "ref"
            if start['type'] == "action":
                start["subtype"] = "list2list"
                start["applies_to"] = "list"
                self.__set_command(start, for_list=True)
        else:

            # DATA or ACTION to a val:

            if start['type'] == "data":
                start['subtype'] = "value"
                start["vert_value"] = None
            if start['type'] == "action":
                start["value"] = None
                start['subtype'] = "list" if next_dir in ("right", "left") else "element"
                self.__set_command(start, for_list=start['subtype'] == "list")


    def __set_command(self, action, for_list):
        "Look up the command for an action strand's value, in its list version if there is one and it applies to a list"
        if action["vert_value"] is None:
            raise RivuletSyntaxError("The action strand is too short to have a command")
        value = str(action["vert_value"])
        if value not in self.command_map:
            raise RivuletSyntaxError(f"There is no command {value} for an action strand")

        command = copy.deepcopy(self.command_map[value])
        list_command = command.pop("list", None)
        if for_list and list_command:
            command = list_command
        if not command:
            raise RivuletSyntaxError(f"Command {value} only applies to lists, but this action strand applies to a single cell")
        action["command"] = command


    def __lex_glyph(self, glyph, errors=None):
        "Returns collection of strands with their interpretations. Adds an error for each that has none, or raises the first if there is no list for them."
        raises = errors is None
        errors = [] if raises else errors

        #FIXME: should ensure that starts and ends are cleared OR TAKE PARAM

        # make glyph rectangular
        glyph = [ln + [' '] * (max([len(i) for i in glyph]) - len(ln)) for ln in glyph]

        starts = self.__find_strand_starts(glyph)
        unreadable = []
        for s in starts:
            try:
                with _errors_at(s):
                    self.__interpret_strand(glyph, s, s)
            except RivuletError as e:
                errors.append(e)
                unreadable.append(s)

        # A horizontal break between top and bottom vs. 
        # a vertical one
        # the bottom strand is only looked for here.
        for s in [s for s in starts if s["type"] == "question_marker" and s not in unreadable]:
            end = s["cells"][-1]
            before = s["cells"][-2] if len(s["cells"]) > 1 else s
            if end["symbol"] == "╶" and end["x"] > before["x"]:
                dirtn = "right"
            elif end["symbol"] == "╴" and end["x"] < before["x"]:
                dirtn = "left"
            else:
                # no gap: e.g. running into the ╶ of a hook extension (╶╮)
                continue
            s["horizontal_break"] = True
            following = self.__get_neighbor(end["x"], end["y"], dirtn, glyph)
            if following != "─":
                errors.append(RivuletSyntaxError("A question strand that ends horizontally must be followed by a ─ to begin its second strand", s))
                continue
            symbol = [l for l in self.lexicon if end["symbol"] in l["symbol"]][0]
            second = {
                "symbol": symbol["symbol"],
                "name": symbol["name"],
                "x": end["x"],
                "y": end["y"],
                "dir": dirtn,
                "pos": "start",
                "type": "question_marker",
                "action": None,
                "value": None,
                "vert_value": None,
                "subtype": None,
                "horizontal_start": True
            }
            try:
                with _errors_at(second):
                    self.__interpret_strand(glyph, second, second)
            except RivuletError as e:
                errors.append(e)
            starts.append(second)

        if raises and errors:
            raise errors[0]
        return starts


    def __has_continuation(self, x, y, program, dirtn):
        "Look for continuations, meant to rule out potential Starts and Ends"
        try:
            neighbor = self.__get_neighbor(x, y, dirtn, program, include_coords=True)
        except IndexError:
            return False # if we are at the edge of the glyph, we can't have a continuation
        if neighbor:
            n_read = [l["readings"] for l in self.lexicon if neighbor["symbol"] in l["symbol"]]
            if n_read:
                n_read = n_read[0]
            if n_read and len([t for t in n_read if OPPOSITE_DIR[dirtn] in t["dir"]])  != 0:
                return True # has a continuation
        return False


    def __match_starts_ends(self, starts, ends):
        matches = []
        for e in ends:
            # build possible Starts for this End
            possible_starts = []

            # start has to have a smaller x value and y value
            # exclude starts where another end would be in its block
            for s in [s for s in starts if s['x'] < e['x'] and s['y'] < e['y']]:
                in_betweens = [os for os in starts if os['x'] >= s['x'] and os['x'] <= e['x'] and os['y'] >= s['y'] and os['y'] <= e['y'] and s != os]

                if len(in_betweens) == 0:
                    possible_starts.append(s)

            if not possible_starts:
                raise RivuletSyntaxError("The end marker has no corresponding start marker", e)

            # get the cloest start for that end
            closest_start = min(possible_starts, key=lambda s: math.dist([s["x"], s["y"]], [e["x"], e["y"]]))

            level = closest_start["level"]
            del closest_start["level"]
            matches.append({"start": closest_start, "end": e, "level": level})

            # remove that starta s a possibility for the ohter ends
            starts.remove(closest_start)

        if len(starts) > 0:
            s = starts[0]
            raise RivuletSyntaxError("The start marker has no matching end marker", s)

        return sorted(matches, key=lambda x: (x["start"]['y'], x["start"]['x']))


    def __locate_glyphs(self, program):
        """Find all the Starts and Ends where:
            - everything in the col left of Start down to End is blank
            - everything in the row below End back to Start is blank
            - the Start and End are not connected to other symbols
            - the Start and End are not on the same line
          Determine level of glyph
        """
        starts = []
        ends = []

        for y, ln in enumerate(program):
            for x in _chars_in_list(self.get_symbol_by_name("start_glyph"), ln):
                # make sure immediate right does not also have start symbol
                # it does not have a continuation up or down
                if (x == len(ln) - 1 or not ln[x+1] in self.get_symbol_by_name("start_glyph")) \
                and not self.__has_continuation(x, y, program, "up") \
                and not self.__has_continuation(x, y, program, "down"):
                    level = 1
                    if x > 0 and ln[x-1] in self.get_symbol_by_name("start_glyph"):
                        # find the level of the glyph by walking to the left
                        for i in reversed(range(0, x)):
                            if ln[i] in self.get_symbol_by_name("start_glyph"):
                                level += 1
                            else:
                                break
                    starts.append({"y":y, "x":x, "level":level})

            for x in _chars_in_list(self.get_symbol_by_name("end_glyph"), ln):
                if not self.__has_continuation(x, y, program, "down") and not self.__has_continuation(x, y, program, "up"):
                    ends.append({"y":y, "x":x})

        # now we have a list of possible starts and ends, pass to match them
        return self.__match_starts_ends(starts, ends)


    def __load_primes(self, glyphs):
        "Load a list of primes up to the length of the longest dimension of any glyph"
        self.primes = [1]
        primes_to_count = max( \
            *[len(i['glyph']) for i in glyphs], \
            *[len(i['glyph'][0]) for i in glyphs] \
        )
        for num in range(2, primes_to_count ** 2):
            if all(num % i != 0 for i in range(2, int(math.sqrt(num)) + 1)):
                self.primes.append(num)
                if len(self.primes) >= primes_to_count:
                    break


    def __remove_blank_lines(self, program):
        "Clear blank lines from top and bottom of a multi-line string"
        if program and (program[0] == [] or set(program[0]) == {' '}):
            program = program[1:]
        if program and (program[-1] == [] or set(program[-1]) == {' '}):
            program = program[:-1]
        return program


    def __prepare_glyphs_for_lexing(self, glyph_locs, program):
        "Returns a set of individual glyphs, each with its level, with the Starts and Ends removed"
        block_tree = []
        for g in glyph_locs:
            # isolate the glyph
            glyph = [row[g["start"]["x"] - g["level"] + 1:g["end"]["x"]+1] \
                     for row in program[g["start"]["y"]:g["end"]["y"]+1]]

            # remove the start and end symbols
            for i in range(0, g["level"]):
                glyph[0][i] = ' '
            glyph[-1][-1] = ' '

            block_tree.append({"level":g["level"], "end_loc":[len(glyph), len(glyph[-1])], "glyph":glyph})

        return block_tree


    def __parse_glyphs(self, glyphs, errors):
        "Arrange Strands in order to be run and fill out with what they assign to, what is tested, etc. Adds any errors to the list, or raises those it can't go on from."

        for glyph in glyphs:
            order = 0
            count_per_list = {}

            # primes list count = max number of lines in a glyph
            for idx in range(len(self.primes)):
                count_per_list[idx] = 0

            # build out new array in sort order
            sorted_tokens = []

            # Tokens read in X, Y order and exclude tokens that run later
            # or modify other tokens
            for token in \
                [t for t in sorted(glyph["tokens"], \
                key=lambda x: (x['x'], x['y'])) \
                    if t["type"] != "question_marker"
                    and t["type"] != "action"]:

                token["list"] = self.primes[token["y"]]
                token["order"] = order
                order += 1

                token["assign_to_cell"] = count_per_list[token["y"]]
                count_per_list[token["y"]] += 1
                sorted_tokens.append(token)

            # Question Markers are to be run last
            # read in vertical order (a second strand that begins
            # horizontally always follows its top strand)
            for idx, token in \
                enumerate([t for t in sorted(glyph["tokens"], \
                key=lambda x: (x.get('horizontal_start', False), x['y'])) if t["type"] == "question_marker"]):

                if idx == 0:
                    token["subtype"] = "first"
                    token["order"] = order
                    order += 1
                    sorted_tokens.append(token)
                    first_qm = token

                    # The end of the top strand chooses the test: vertical vs horizontal
                    if token.get("horizontal_break"):
                        token["test"] = "nonzero"
                    else:
                        token["test"] = "positive"

                    if token["x"] < token["end_x"]:
                        token["position"] = "right"
                        token["block_type"] = "while"
                    else:
                        token["position"] = "left"
                        token["block_type"] = "if"
                elif idx == 1:
                    token["subtype"] = "second"
                    if first_qm["end_x"] != token["x"] or first_qm["end_y"] != token["y"]:
                        raise RivuletSyntaxError("A second question marker must begin just below where the first ends", token)
                    first_qm["second"] = token

                    last_marker_type = [x for x in self.lexicon if token["cells"][-1]["symbol"] in x["symbol"]]
                    if len(last_marker_type) == 0:
                        raise RivuletSyntaxError("Could not determine end of second question marker in a set", token)
                    last_marker_type = last_marker_type[0]
                    first_qm["end_pos"] = last_marker_type["name"]
                    if first_qm["end_pos"] == "horizontal":
                        first_qm["applies_to"] = "list"
                        first_qm["ref_list"] = first_qm["ref_cell"][0]
                        del first_qm["ref_cell"]
                    else:
                        first_qm["applies_to"] = "cell"
                else:
                    raise RivuletSyntaxError("Invalid number of question markers: only 0 or 2 are allowed in a glyph", token)

                # get ref cell (or list) for the question marker
                ref = [t for t in sorted_tokens if t["y"] == token["y"] and t["x"] < token["x"]]

                if not ref:
                    # no data cells have been declared for this list before where the ref points
                    token["ref_cell"] = [self.primes[token["y"]], 0]
                else:
                    # the ref points to somewhere else in the list
                    token["ref_cell"] = [self.primes[token["y"]], max((t["assign_to_cell"] for t in ref if t["x"] < token["x"] and "assign_to_cell" in t), default=-1) + 1]

            # Ref markers determine their reference cells
            # Also do for question marker in case needed
            for token in [t for t in sorted_tokens if t["subtype"] == "ref"]:
                ref = [t for t in sorted_tokens if t["y"] == token["end_y"] and t["x"] < token["end_x"]]
                if not ref:
                    # no data cells have been declared for this list before where the ref points
                    token["ref_cell"] = [self.primes[token["end_y"]], 0]
                else:
                    # the ref points to somewhere else in the list
                    token["ref_cell"] = [self.primes[token["end_y"]], max((t["assign_to_cell"] for t in ref if t["x"] < token["end_x"] and "assign_to_cell" in t), default=-1) + 1]

            # Action strands are added to their respective data strands
            # The top action strand for an x value goes to the top data strand for that x value
            # Those with no data strand to go to are not run
            curr_x = None
            x_count = 0
            for actiontoken in \
                [t for t in sorted(glyph["tokens"], \
                    key=lambda x: (x['x'], x['y'])) \
                    if t["type"] == "action"]:
                if int(actiontoken["x"]) == curr_x:
                    x_count += 1
                else:
                    x_count = 0
                    curr_x = int(actiontoken["x"])
                datanodes = [t for t in sorted_tokens \
                    if t["type"] == "data" and t["x"] == actiontoken["x"]]
                if x_count >= len(datanodes):
                    glyph["unused_actions"].append(actiontoken)
                for idx, datanode in enumerate(datanodes):
                    if x_count == idx:
                        datanode["action"] = actiontoken
                        datanode["action"]["command_note"] = actiontoken["command"]["note"]
                        datanode["action"]["command"] = actiontoken["command"]["name"]
                        if datanode["action"]["command"] == "pop_and_append" and datanode["subtype"] == "value":
                            errors.append(RivuletSyntaxError("pop_and_append needs a reference strand: this one is a value, with no cell to pop", datanode))
                        elif actiontoken["subtype"] == "list2list" and datanode["subtype"] == "value":
                            errors.append(RivuletSyntaxError("A list to list action needs a reference strand: this one is a value, with no list to read from", datanode))
            for token in sorted_tokens:
                if token["subtype"] == "first":
                    if "second" not in token:
                        errors.append(RivuletSyntaxError("Question marker without a second marker", token))
            glyph['tokens'] = sorted_tokens


    def __check_places(self, program, glyphs):
        """Check that every strand is inside a glyph, before any is read. What is outside would be ignored, and what is
        left of a strand cut off at the edge of a glyph may mean something else.

        Fills in the "lines" that are inside each glyph. Returns the errors, and the ids of glyphs with strands cut off.
        """
        errors = []
        cut = set()
        markers = set()
        for glyph in glyphs:
            glyph["lines"] = []
            top, left, bottom, right = self.__edges(glyph)
            markers.update((top, left + i) for i in range(glyph["level"]))
            markers.add((bottom, right))

        def is_inside(glyph, y, x):
            top, left, bottom, right = self.__edges(glyph)
            return top <= y <= bottom and left <= x <= right

        for line in trace_lines(program):
            if markers.issuperset(line):
                continue

            glyph = next((g for g in glyphs if any(is_inside(g, *place) for place in line)), None)
            if glyph:
                if all(is_inside(glyph, *place) for place in line):
                    glyph["lines"].append(line)
                    continue
                _, _, bottom, right = self.__edges(glyph)
                marker = "end" if any(y > bottom or x > right for y, x in line) else "start"
                error = RivuletSyntaxError(f"The strand goes past the {marker} marker, and is cut off there")
                error.position = next(place for place in line if is_inside(glyph, *place))
                cut.add(glyph["id"])
            else:
                signs = {program[y][x] for y, x in line}
                if len(line) == 1:
                    continue # may well be part of a comment
                if signs in ({"─"}, {"│"}):
                    # not a strand, which has a hook or a half line
                    error = RivuletWarning("The line is outside the glyph, so it is ignored")
                else:
                    error = RivuletSyntaxError("The strand is outside the glyph")
                error.position = line[0]

                # it goes by the glyph to its left, whose end marker is likely misplaced, or else the one to its right
                y, x = line[0]
                beside = [g for g in glyphs if self.__edges(g)[0] <= y <= self.__edges(g)[2]]
                before = [g for g in beside if g["source"]["x"] < x]
                glyph = max(before, key=lambda g: g["source"]["x"], default=None) \
                    or min(beside, key=lambda g: g["source"]["x"], default=None)

            if glyph:
                top, left, _, _ = self.__edges(glyph)
                error.position = (error.position[0] - top, error.position[1] - left)
                error.locate(glyph, self.primes)
            else:
                error.message = error.message.replace("the glyph", "every glyph")
                error.locate_in_file()
            (self.warnings if isinstance(error, RivuletWarning) else errors).append(error)
        return errors, cut


    def __edges(self, glyph):
        "The first row and column of a glyph in the source, and the last"
        top, left = glyph["source"]["y"], glyph["source"]["x"]
        rows, columns = glyph["end_loc"]
        return top, left, top + rows - 1, left + columns - 1


    def __read_glyph(self, glyph):
        "Read the strands of a glyph in place. Returns the errors, with positions relative to the glyph."
        errors = []
        try:
            tokens = self.__lex_glyph(glyph["glyph"], errors)
            self.__warn_of_unread_lines(glyph, tokens)
            if errors:
                return self.__merge_errors(glyph, errors)

            # set before __parse_glyphs nests action and second question strands
            for idx, token in enumerate(tokens):
                token["id"] = f"g{glyph['id']}-s{idx}"

            # re-arranges and decorates the tokens for the glyph in place
            glyph["tokens"] = tokens
            self.__parse_glyphs([glyph], errors)
        except RivuletError as e:
            errors.append(e)
        except Exception as e: # pylint: disable=broad-exception-caught
            # one that can't be read in a way not checked for should not hide the errors in others
            errors.append(InternalError(f"The glyph could not be read ({type(e).__name__}: {e})"))
        return errors


    def __merge_errors(self, glyph, errors):
        "Leave one error for each line, which has two if it was read from both ends"
        top, left, _, _ = self.__edges(glyph)
        merged = {}
        for e in errors:
            place = (top + e.position[0], left + e.position[1])
            line = next((i for i, line in enumerate(glyph["lines"]) if place in line), place)
            if line not in merged:
                merged[line] = e
            elif "question_marker" not in (e.strand_type, merged[line].strand_type):
                merged[line].message = "The strand has a hook at both ends. It must end on a straight line or a location marker"
        return list(merged.values())


    def __warn_of_unread_lines(self, glyph, tokens):
        top, left, _, _ = self.__edges(glyph)
        read = {(top + c["y"], left + c["x"]) for t in tokens for c in [t] + t["cells"] if c}
        for line in glyph["lines"]:
            if read.isdisjoint(line):
                y, x = line[0]
                warning = RivuletWarning("The line is ignored, as it does not begin as a strand does", {"y": y - top, "x": x - left})
                warning.locate(glyph, self.primes)
                self.warnings.append(warning)


    def parse_program(self, program, errors=None):
        """Parse a Rivulet program and return a list of commands

        This finds the glyphs, then checks that every strand is inside one, then reads the strands of each glyph by
        itself. A glyph with a strand cut off at its edge is not read, as what is left could mean anything.

        errors: a list to add all errors to. Glyphs with errors then have no "tokens", and are not "is_read".
            Without this, the first error is raised, with the others in it. Either way, one is raised if the glyphs
            themselves can't be found.

        Anything that is probably a mistake but does not stop the program is in self.warnings.
        """
        self.warnings = []

        # turn into a grid
        program = [list(ln) for ln in program.splitlines()]

        full_program = program
        program = self.__remove_blank_lines(program)
        first_row = 0 if program and program[0] is full_program[0] else 1
        try:
            glyph_locs = self.__locate_glyphs(program)
        except RivuletError as e:
            e.locate_in_file(first_row)
            raise

        if not glyph_locs:
            raise RivuletSyntaxError("No glyph found")

        glyphs = self.__prepare_glyphs_for_lexing(glyph_locs, program)

        # Where each glyph's upper left falls in the source (zero-based). Adding
        # a strand cell's x and y gives that character's column and row.
        for idx, (glyph, loc) in enumerate(zip(glyphs, glyph_locs)):
            glyph["id"] = idx
            glyph["source"] = {
                "x": loc["start"]["x"] - loc["level"] + 1,
                "y": loc["start"]["y"] + first_row
            }

        # now that we know the size of the largest glyph, we calculate
        # the primes for the whole program
        self.__load_primes(glyphs)

        found, cut = self.__check_places(full_program, glyphs)

        for glyph in glyphs:
            glyph["tokens"] = []
            glyph["unused_actions"] = []
            glyph["is_read"] = False
            if glyph["id"] in cut:
                continue

            errors_here = self.__read_glyph(glyph)
            for e in errors_here:
                if e.position is None:
                    e.position = (0, glyph["level"] - 1) # the start marker
                e.locate(glyph, self.primes)
            found += errors_here
            if errors_here:
                glyph["tokens"] = []
                glyph["unused_actions"] = []
                continue

            glyph["is_read"] = True
            for action in glyph["unused_actions"]:
                warning = RivuletWarning("The action strand does nothing. Its hook must be in the same column as the hook of a data strand that has no other action", action)
                warning.locate(glyph, self.primes)
                self.warnings.append(warning)

        for g in glyphs:
            g["list_size"] = len(g["glyph"])

        def reading_order(e):
            return (len(glyphs) if e.glyph is None else e.glyph, e.position)
        found.sort(key=reading_order)
        self.warnings.sort(key=reading_order)

        if errors is not None:
            errors += found
        elif found:
            found[0].others = found[1:]
            raise found[0]

        return glyphs
