"""Bridge the normal Qt console input path to drill-only miss evidence."""
from qt import QObject, Qt, pyqtSignal

from retype.services.chords import WORD_RE
from retype.services.drill_evidence import DrillEvidence


def direct_outputs(chords):
    outputs = {}
    for key, chord in chords.items():
        for route in (chord, *getattr(chord, 'alternatives', ())):
            output = getattr(route, 'output', None) or key
            if isinstance(output, str) and WORD_RE.fullmatch(output) and \
               output.lower() == key:
                outputs[output] = key
    return outputs


class DrillInputObserver(QObject):
    probableMiss = pyqtSignal(str, str)

    def __init__(self, console, book_view, direct_outputs, targets, parent=None):
        super().__init__(parent)
        self.console = console
        self.book_view = book_view
        self.targets = set(targets)
        self.direct_outputs = dict(direct_outputs)
        self.evidence = DrillEvidence(direct_outputs)
        console.keyPressAboutToBeProcessed.connect(self._before_key)
        console.textChanged.connect(self._changed)
        console.textEdited.connect(self._edited)

    def close(self):
        self.console.keyPressAboutToBeProcessed.disconnect(self._before_key)
        self.console.textChanged.disconnect(self._changed)
        self.console.textEdited.disconnect(self._edited)
        self.evidence.reset()

    def _before_key(self, event):
        cursor = self.console.textCursor()
        text = self.console.text()
        output = event.text()
        allowed = (Qt.KeyboardModifier.NoModifier, Qt.KeyboardModifier.ShiftModifier)
        if event.modifiers() not in allowed:
            output = ''
        expected = None
        position = self.book_view.cursor_pos
        persistent = self.book_view.persistent_pos
        if position is not None and persistent is not None and \
           cursor.position() == position - persistent and len(text) == cursor.position():
            for match in WORD_RE.finditer(self.book_view.tobetyped):
                if match.start() == position:
                    word = match.group()
                    key = self.direct_outputs.get(word)
                    if key in self.targets:
                        expected = (word, key)
                    break
                if match.start() > position:
                    break
        timestamp = self.book_view.stats_dock.chord_detector.timestamp_for_event(event)
        self.evidence.before_key(text, cursor.position(), cursor.hasSelection(),
                                 output, timestamp, expected)

    def _changed(self, text):
        if not text and self.console.edit._user_key_event is None:
            self.evidence.reset()
        else:
            self.evidence.changed(text)

    def _edited(self, text):
        result = self.evidence.edited(text)
        if result is not None:
            self.probableMiss.emit(*result)
