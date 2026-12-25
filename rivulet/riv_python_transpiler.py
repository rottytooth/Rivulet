"Summarize strands or translate to pseudo-code"

class PythonTranspiler:
    "Summarize strands or translate to pseudo-code"
    #FIXME: This should have a base class for Printer/Transpiler to handle pseudo-code and desciption

    def glyph_pseudo(self, glyph):
        "Return pseudo-code for the glyph"

        retstr = ""
        def a(txt, endline=False):
            nonlocal retstr

            retstr += txt
            if endline:
                retstr += "\n"

        a(f"level: {glyph["level"]}",True)
        for token in glyph["tokens"]:
            a(self.strand_pseudo(token), True)
        return retstr

    def strand_pseudo(self, token):
        """Return pseudo-code for a data strand and its action, or for a question

        token: a strand from glyph["tokens"], which holds its action or second strand
        """
        retstr = ""
        def a(txt, endline=False):
            nonlocal retstr

            retstr += txt
            if endline:
                retstr += "\n"

        if token["type"] == "question_marker":
            a(f"block_type = {token["block_type"]}", True)
            nonzero = token["test"] == "nonzero"
            test = "== 0" if nonzero else "<= 0"
            if token["applies_to"] == "list":
                if nonzero:
                    a(f"if (list{token['ref_list']}) is empty or all x == 0: roll back")
                else:
                    a(f"if (list{token['ref_list']}) is empty, all x == 0, or has x < 0: roll back")
            else:
                a(f"if {token['ref_cell']} {test}: roll back")
        elif token["action"] and "command" in token["action"]:

            subject = f"list{token['list']}[{token['assign_to_cell']}]"

            if token["action"]["subtype"] in ("list", "list2list"):
                subject = f"list{token['list']}"

            if token["action"]["command"] == "subtraction_assignment":
                a(f"{subject} -= ")
            elif token["action"]["command"] == "multiplication_assignment":
                a(f"{subject} *= ")
            elif token["action"]["command"] == "division_assignment":
                a(f"{subject} /= ")
            elif token["action"]["command"] == "mod_assignment":
                a(f"{subject} %= ")
            elif token["action"]["command"] == "reverse_mod_assignment":
                a(f"{subject} rev %= ")
            elif token["action"]["command"] == "reverse_subtraction_assignment":
                a(f"{subject} rev -= ")
            elif token["action"]["command"] == "reverse_division_assignment":
                a(f"{subject} rev /= ")
            elif token["action"]["command"] == "root_assignment":
                a(f"{subject} root= ")
            elif token["action"]["command"] == "exponent_assignment":
                a(f"{subject} ^= ")
            elif token["action"]["command"] == "overwrite":
                a(f"{subject} = ")
            elif token["action"]["command"] == "append":
                # this should always be a list
                a(f"{subject} append ")
            elif token["action"]["command"] == "insert":
                # this should always be a cell
                a(f"list{token['list']} before cell {token['assign_to_cell']} insert ")
            elif token["action"]["command"] == "pop":
                # only a ref has a cell to remove
                a(f"{subject} += pop " if token["subtype"] == "ref" else f"{subject} += ")
            elif token["action"]["command"] == "pop_and_append":
                # this should always be a list
                a(f"{subject} pop/appends ")
            else:
                a(f"{subject} += ")
        elif token["subtype"] in ("list2list","list"):
            a(f"for each cell in list{token['list']} += ")
        else:
            a(f"list{token['list']}[{token['assign_to_cell']}] += ")

        if token["subtype"] == "value":
            a(str(token['value']))
        if token["subtype"] == "ref":
            if token["action"] and token["action"]["subtype"] == "list2list":
                # in this case, we refer to the whole list
                a(f"list{token['ref_cell'][0]}")
            else:
                a(f"list{token['ref_cell'][0]}[{token['ref_cell'][1]}]")
        return retstr
    
    def glyph_drawn(self, glyph):
        "Print the literal glyph (does not include level markings)"
        retstr = ""
        for y in glyph:
            for x in y:
                retstr += x
            retstr += "\n"
        return retstr

    def print_program(self, parse_tree):
        "Summarize the program"
        #FIXME: Move pseudo to another method in base class (to be created)
        retstr = ""
        for idx, glyph in enumerate(parse_tree):
            retstr += f"\nglyph {idx}\n"

            retstr += self.glyph_drawn(glyph["glyph"])
            retstr += "GLYPH_SUMMARY\n"
            retstr += self.glyph_pseudo(glyph)

        print(retstr)
