"""Conservative finalized substitution evidence for Daily Drill input.

The caller feeds pre-key editor snapshots and confirms each projected edit via
Qt's user-edited signal. No raw input is persisted by this service.
"""
from math import isfinite

from retype.services.chord_detection import (MAX_BURST_MILLISECONDS,
                                             MAX_INTERCHAR_MILLISECONDS)
from retype.services.chords import WORD_RE


class DrillEvidence:
    def __init__(self, direct_outputs):
        self.direct_outputs = dict(direct_outputs)
        self.reset()

    def reset(self):
        self.characters = []
        self.timestamps = []
        self.expected = None
        self.tainted = False
        self.pending = None
        self.seen = False

    def before_key(self, text, cursor, selected, output, timestamp, expected=None):
        """Project a single user key; expected is (source word, target key)."""
        if self.pending is not None:
            self.tainted = True
            self.pending = None
        self.seen = False
        if selected or cursor != len(text) or not isinstance(output, str) or \
           len(output) != 1 or not output.isprintable() or \
           not isinstance(timestamp, (int, float)) or not isfinite(timestamp):
            self.tainted = True
            return
        is_word = WORD_RE.fullmatch(output) is not None
        if is_word:
            if not self.characters:
                if (text and WORD_RE.fullmatch(text[-1])) or expected is None:
                    self.tainted = True
                    return
                self.expected = expected
            if self.timestamps and (timestamp < self.timestamps[-1] or
                    timestamp - self.timestamps[-1] > MAX_INTERCHAR_MILLISECONDS or
                    timestamp - self.timestamps[0] > MAX_BURST_MILLISECONDS):
                self.tainted = True
            self.pending = (text + output, 'word', output, timestamp)
        else:
            self.pending = (text + output, 'delimiter', output, timestamp)

    def changed(self, text):
        if self.pending is None or text != self.pending[0]:
            self.tainted = True
            self.pending = None
        else:
            self.seen = True

    def edited(self, text):
        pending = self.pending
        self.pending = None
        if pending is None or pending[0] != text or not self.seen:
            self.tainted = True
            return None
        _, kind, output, timestamp = pending
        if kind == 'word':
            self.characters.append(output)
            self.timestamps.append(timestamp)
            return None
        token = ''.join(self.characters)
        result = None
        if not self.tainted and len(self.characters) >= 2 and \
           self.expected is not None:
            source, key = self.expected
            observed = self.direct_outputs.get(token)
            if observed is not None and observed != key and \
               token.casefold() != source.casefold():
                result = (key, observed)
        self.reset()
        return result
