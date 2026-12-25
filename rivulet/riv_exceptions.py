"Exceptions used by the Rivulet parser and interpreter"

class RivuletError(Exception):
    """An error in reading or running a program

    position: row and column of a character in the strand or marker at fault, or None if there isn't one.
        It is relative to the glyph until the parser calls locate or locate_in_file.
    glyph: index of the glyph it is in, or beside, if any
    strand_type: the type of the strand at fault, if it could not be read
    others: more errors found in the same program, when only this one can be raised
    """
    label = "ERROR"

    def __init__(self, message, at=None):
        "at: anything with the x and y of the character, such as a strand"
        super().__init__(message)
        self.message = message
        self.position = None if at is None else (at["y"], at["x"])
        self.glyph = None
        self.strand_type = None
        self.where = None
        self.others = []

    def __str__(self):
        text = f"{self.label}: {self.where + ': ' if self.where else ''}{self.message}"
        return "\n".join([text] + [str(e) for e in self.others])

    def locate(self, glyph, primes):
        y, x = self.position
        self.glyph = glyph["id"]
        self.where = f"Glyph {glyph['id'] + 1}, line {primes[y]}"
        self.position = (glyph["source"]["y"] + y, glyph["source"]["x"] + x)

    def locate_in_file(self, first_row=0):
        self.position = (self.position[0] + first_row, self.position[1])
        self.where = f"Line {self.position[0] + 1} of the file"

class RivuletSyntaxError(RivuletError):
    "An issue with strand- or glyph-level syntax"
    label = "SYNTAX ERROR"

class InternalError(RivuletError):
    "An internal issue with the interpreter"
    label = "INTERNAL ERROR"

class RivuletWarning(RivuletError):
    label = "WARNING"
