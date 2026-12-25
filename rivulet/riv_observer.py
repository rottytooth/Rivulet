"Observes a Rivulet program as it runs"

class Observer:
    """Follows the progress of a Rivulet program -- used by the Debugger
    """

    def block_started(self, block, is_repeat):
        """A block begins: a list of glyphs, and of lists for the blocks inside it

        is_repeat: whether it was already running, and one of its questions had it begin again
        """

    def block_ended(self, block, is_repeat):
        "The block, or this repeat of it, is over. If it was a repeat, the one before goes on where it left off."

    def strand_started(self, glyph, token):
        "A data strand and its action, or a question, is about to run"

    def strand_ended(self, glyph, token, state, succeeds):
        "Strand was run. `succeeds` is the answer to a question, or None if it was not one."

    def rolled_back(self, glyph, state):
        "A question in this glyph failed. The state is again as it was when the block, or this repeat of it, began."
