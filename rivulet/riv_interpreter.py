"Interpreter for the Rivulet programming language"
import ast
import copy
import json
import math
from argparse import ArgumentParser
from enum import Enum

from rivulet.riv_exceptions import RivuletSyntaxError
from rivulet.riv_observer import Observer
from rivulet.riv_parser import Parser
from rivulet.riv_python_transpiler import PythonTranspiler
from rivulet.riv_svg_generator import SvgGenerator
from rivulet.riv_themes import Themes
from rivulet import __version__

VERSION = __version__

class Interpreter:
    "Interpreter for the Rivulet programming language, main entry point"

    class OutputOption(Enum):
        none = 'none'
        unicode = 'unicode'
        numeric = 'numeric'

    Action = Enum('Action', [
        ('rollback', 1),    # undo all changes to state and exit block
        ('cont', 2),        # continue to next glyph
        ('repeat', 3)       # repeat the block
    ])


    def __init__(self):
        self.outfile = None
        self.verbose = False
        self.debug = None
        self.observer = Observer()
        self.output = Interpreter.OutputOption.none


    def interpret_file(self, progfile, verbose, inp, output):
        "Interpret a Rivulet program file"
        self.verbose = verbose
        self.output = output

        with open(progfile, "r", encoding="utf-8") as file:
            program = file.read()

        return self.interpret_program(program, verbose, inp)


    def interpret_program(self, program:str, verbose:bool, start_state = None, debug = None, observer = None):
        """Interpret a Rivulet program passed by text
        
        program: program text as string
        verbose: flag
        debug: callback function called in the processing of each glyph
        observer: a riv_observer.Observer, told about each strand as it runs
        """
        self.verbose = verbose
        self.observer = observer or Observer()

        parser = Parser()

        glyphs = parser.parse_program(program)

        self.__interpret(glyphs, start_state, debug)


    def __interpret(self, glyphs, start_state = None, debug = None):
        state = dict([(1,[])])

        prime_size = max(glyphs, key=lambda x: x["list_size"])["list_size"]

        # initialize state with lists required
        for num in range(2, prime_size ** 2):
            if all(num % i != 0 for i in range(2, int(math.sqrt(num)) + 1)):
                state[num] = []
                if len(state) >= prime_size:
                    break

        # add input if there is any
        if start_state:
            # if input is provided, initialize list 2 with it
            state[2] = start_state

        if self.verbose:
            self.debug = PythonTranspiler()

        for idx, g in enumerate(glyphs):
            g["id"] = idx

        parse_tree = self.__treeify_glyphs(copy.deepcopy(glyphs), 1, [])

        self.__decorate_blocks(parse_tree, 0, None)

        state = self.__interpret_block(parse_tree, state, debug)

        def convert_num(n):
            # convert to int, used for numeric output
            if isinstance(n, float) and n.is_integer():
                return int(n)
            return n

        if 1 in state:
            if self.output == Interpreter.OutputOption.unicode:
                print("".join(chr(math.floor(num)) \
                            for num in state[1] \
                                if 0 <= num <= 0x10FFFF))
            elif self.output == Interpreter.OutputOption.numeric:
                converted = [convert_num(num) for num in state[1]]
                print(" ".join(str(num) \
                            for num in converted))

        if debug:
            debug(state)




    def __treeify_glyphs(self, glyphs, curr_level, tree):
        "Reorganize a flat list of glyphs into a tree by level"
        if glyphs[0]["level"] == curr_level:
            tree.append(glyphs.pop(0))
        elif glyphs[0]["level"] > curr_level:
            level = []
            tree.append(level)
            self.__treeify_glyphs(glyphs, curr_level + 1, level)
        else:
            # go back up one level
            return tree

        if len(glyphs) > 0:
            self.__treeify_glyphs(glyphs, curr_level, tree)

        return tree


    def __decorate_blocks(self, block, level, following = None):
        "for each glyph in a block, link to glyphs that start the block or first fall after it"
        first = None
        for idx, g in enumerate(block):

            # find first glyph for block, even if it is in a sub-block
            if idx == 0:
                first = g
                while isinstance(first, list):
                    first = first[0]

            if not isinstance(g, list):
                g["first"] = first["id"]
                g["level"] = level
                if following:
                    g["following"] = following["id"]
                else:
                    g["following"] = None
            else:
                # set following to the next glyph in the block or its first descendent
                # if there are no more, allow it to remain the existing following
                if idx < len(block) - 1:
                    f = block[idx + 1]
                    while isinstance(f, list):
                        f = f[0]
                    if not isinstance(f, list):
                        following = f
                self.__decorate_blocks(g, level + 1, following)


    def __interpret_block(self, parse_tree, state, debug = False):

        self.observer.block_started(parse_tree, False)
        rollback_state = copy.deepcopy(state)
        next_glyph = 0

        # Each repeat of the block runs inside the iteration that asked for it, which goes on from its next glyph once the repeat is over. These are those waiting, kept in a list as a long loop would be too deep to recurse.
        waiting = []

        while True:
            if next_glyph == len(parse_tree):
                self.observer.block_ended(parse_tree, bool(waiting))
                if not waiting:
                    return state
                next_glyph, rollback_state = waiting.pop()
                continue

            g = parse_tree[next_glyph]
            next_glyph += 1
            if isinstance(g, list):
                state = self.__interpret_block(g, state, debug)
                continue

            action = self.__interpret_glyph(g, state, debug)
            if action == self.Action.rollback:
                state = copy.deepcopy(rollback_state)
                self.observer.rolled_back(g, state)
                next_glyph = len(parse_tree) # a rollback also exits the block
            elif action == self.Action.repeat:
                waiting.append((next_glyph, rollback_state))
                self.observer.block_started(parse_tree, True)
                rollback_state = copy.deepcopy(state)
                next_glyph = 0


    def __interpret_glyph(self, glyph, state, debug = False) -> Action:

        retval = self.Action.cont

        for token in glyph["tokens"]:
            self.observer.strand_started(glyph, token)
            succeeds = None
            if token["type"] == "question_marker":
                retval = self.__resolve_question(token, state)
                succeeds = retval != self.Action.rollback
            else: # is a value or a ref marker

                # if the cell is not in the list, initialize it to zero
                if 'assign_to_cell' in token and \
                    len(state[token['list']]) == token['assign_to_cell'] and \
                        (not token["action"] or not "command" in token["action"] or \
                        not token["action"]["command"] in ["pop_and_append","append"]):
                    state[token['list']].append(0)
                # elif 'assign_to_cell' in token and len(state[token['list']]) < token['assign_to_cell']:
                #     # shouldn't be possible
                #     pass

                source = None

                list2list = not token["action"] is None and \
                    "subtype" in token["action"] and \
                    token["action"]["subtype"] == "list2list"

                # find source item
                if list2list:
                    # the token will have ref_cell but it's actually just the list,
                    # the first value, that indicates this
                    source = state[token["ref_cell"][0]]
                if token["subtype"] == "value":
                    source = token["value"]
                elif token["subtype"] == "ref" and \
                    (not "action" in token or not token["action"] or \
                    not "subtype" in token["action"] or \
                    not token["action"]["subtype"] or \
                    token["action"]["subtype"] != "list2list"):
                    # rule out list2list, which has a special case for source
                    # FIXME: simpler way to test for all this?

                    if not token["ref_cell"][0] in state:
                        raise RivuletSyntaxError("List reference out of bounds")

                    if token["ref_cell"][1] >= len(state[token["ref_cell"][0]]):
                        # this cell has not yet been populated
                        source = 0
                    else:
                        source = state[token["ref_cell"][0]][token["ref_cell"][1]]

                # find item to apply to
                if list2list:
                    # special case for pop/append: moves everything, leaving the source empty
                    if token["action"]["command"] == "pop_and_append":
                        # emptied first, in case both are the same list
                        state[token["ref_cell"][0]] = []
                        state[token["list"]].extend(source)
                    elif token["action"]["command"] == "append":
                        state[token["list"]].extend(state[token["ref_cell"][0]])
                        # ref_cell[0] is the source list
                    else:
                        for a in range(len(state[token["list"]]), len(source)):
                            # append zeroes to create space for the new values
                            state[token["list"]].append(0)
                        for i in range(len(source)):
                            state[token["list"]][i] = self.__resolve_cmd(token, state[token["list"]][i], source[i])
                elif token["action"] is None or "command" not in token["action"]:
                    # defaults to add_assign
                    state[token["list"]][token["assign_to_cell"]] += source
                elif token["action"]["command"] == "insert":
                    state[token["list"]].insert(token["assign_to_cell"], source)
                elif token["action"]["command"] == "append":
                    state[token["list"]].append(source)
                elif token["action"]["command"] == "pop":
                    state[token["list"]][token["assign_to_cell"]] += source
                    if token["subtype"] == "ref":
                        state[token["ref_cell"][0]].pop(token["ref_cell"][1])
                elif token["action"]["command"] == "pop_and_append":
                    state[token["list"]].append(state[token["ref_cell"][0]].pop(token["ref_cell"][1]))
                elif token["action"]["subtype"] == "list":
                    for i in range(len(state[token["list"]])):
                        state[token["list"]][i] = self.__resolve_cmd(token, state[token["list"]][i], source)
                else:
                    state[token["list"]][token["assign_to_cell"]] = self.__resolve_cmd(token, state[token["list"]][token["assign_to_cell"]], source)

            self.observer.strand_ended(glyph, token, state, succeeds)

        if debug:
            debug(copy.deepcopy(state))
        if self.verbose:
            print(self.debug.glyph_drawn(glyph["glyph"]))
            print(self.debug.glyph_pseudo(glyph))
            self.__print_state(state)
            print("\n")
        elif self.output == Interpreter.OutputOption.none:
            print(" ")
            print(f"glyph: {glyph['id']}")
            print("\n".join([f"{k}: {v}" for k, v in state.items() if v]))

        return retval


    def __print_state(self, state):
        last_non_empty = None
        for k in sorted(state.keys(), reverse=True):
            if state[k]:
                last_non_empty = (k, state[k])
                break
        if not last_non_empty or len(last_non_empty) == 0:
            print(state)
            return

        truncated_state = {k: v for k, v in state.items() if k <= last_non_empty[0]}
        print(truncated_state)


    def print_and_exit(self, progfile):
        "Print source and pseudo-code for complete program"
        with open(progfile, "r", encoding="utf-8") as file:
            program = file.read()
        parser = Parser()
        glyphs = parser.parse_program(program)

        self.debug = PythonTranspiler()        
        print(self.debug.print_program(glyphs))


    def draw_svg(self, progfile, theme):
        "Generate an SVG of the program source code"
        with open(progfile, "r", encoding="utf-8") as file:
            program = file.read()
        parser = Parser()
        glyphs = parser.parse_program(program)
        svg = SvgGenerator(Themes[theme])
        svg.generate(glyphs)


    def __resolve_cmd(self, token, initial_value, assign_value):
        if not token["action"] or not "command" in token["action"]:
            raise RivuletSyntaxError("No command found in token")

        match token["action"]["command"]:
            case "addition_assignment":
                return initial_value + assign_value
            case "subtraction_assignment":
                return initial_value - assign_value
            case "reverse_subtraction_assignment":
                return assign_value - initial_value
            case "overwrite":
                return assign_value
            case "multiplication_assignment":
                return initial_value * assign_value
            case "division_assignment":
                return initial_value / assign_value
            case "reverse_division_assignment":
                return assign_value / initial_value
            case "mod_assignment":
                return initial_value % assign_value
            case "reverse_mod_assignment":
                if initial_value == 0:
                    return 0
                return assign_value % initial_value
            case "exponent_assignment":
                return initial_value ** assign_value
            case "root_assignment":
                return initial_value ** (1 / assign_value)


    def __resolve_question(self, token, state) -> Action:
        retval = self.Action.cont

        succeeds = False

        # "positive" (> 0) or "nonzero" (!= 0), set by the end of the top question strand
        nonzero = token["test"] == "nonzero"

        if token["applies_to"] == "cell":
            if len(state[token["ref_cell"][0]]) <= token["ref_cell"][1]:
                succeeds = False
            else:
                value = state[token["ref_cell"][0]][token["ref_cell"][1]]
                succeeds = value != 0 if nonzero else value > 0
        elif token["applies_to"] == "list":
            if len(state[token["ref_list"]]) == 0:
                succeeds = False
            elif all(i == 0 for i in state[token["ref_list"]]):
                succeeds = False
            else:
                succeeds = nonzero or not any(i < 0 for i in state[token["ref_list"]])
        else:
            raise RivuletSyntaxError("Could not determine what question marker applies to")

        if succeeds:
            if token["block_type"] == "while":
                retval = self.Action.repeat
        else:
            retval = self.Action.rollback

        return retval

def list_of_ints(arg):
    return list(map(int, arg.split(',')))

def main():
    """Main entry point for interpreter"""

    arg_parser = ArgumentParser(description=f'Rivulet Interpreter {VERSION}',
                            epilog='More at https://danieltemkin.com/Esolangs/Rivulet')

    arg_parser.add_argument('progfile', metavar='progfile', type=str,
                        help='Rivulet program file')
    
    arg_parser.add_argument('-i', dest='input', type=list_of_ints, default=None,
                        help='input parameter, to load in list 2')

    arg_parser.add_argument('-p', dest='print', action="store_true", default=False,
                        help='parse and print interpretation of each glyph, then exit')

    arg_parser.add_argument('-v', dest='verbose', action='store_true',
                        default=False, help='verbose logging')

    arg_parser.add_argument('-o', dest='output', type=Interpreter.OutputOption, default=Interpreter.OutputOption.none, choices=list(Interpreter.OutputOption))

    arg_parser.add_argument('--svg', dest='svg', action='store_true', default=False,
                        help='generate svg of program, then exit')
    arg_parser.add_argument('--theme', dest='color_set', default="default", help="color scheme for svg")
    args = arg_parser.parse_args()

    intr = Interpreter()

    if args.print:
        intr.print_and_exit(args.progfile)
        exit(0)
    if args.svg:
        intr.draw_svg(args.progfile, args.color_set)
        exit(0)

    intr.interpret_file(args.progfile, args.verbose, args.input, args.output)

if __name__ == "__main__":
    main()
