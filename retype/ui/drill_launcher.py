"""Prepare a Daily Drill from the local shelf and open it in BookView."""
from datetime import date

from qt import QObject, QProgressDialog, QTimer, Qt

from retype.controllers.library import BookWrapper, LibraryItem
from retype.services.chords import WORD_RE
from retype.services.drill_indexer import DrillIndexer
from retype.services.drill_review import learned_words, select_due
from retype.services.drill_review_storage import DrillReviewStorage
from retype.services.drill_session import validate_plan
from retype.services.drill_shelf import DrillShelfScan
from retype.ui.drill_session_view import DrillSessionView, show_missing_words


def direct_outputs(chords):
    outputs = {}
    for key, chord in chords.items():
        for route in (chord, *getattr(chord, 'alternatives', ())):
            output = getattr(route, 'output', None) or key
            if isinstance(output, str) and WORD_RE.fullmatch(output) and \
               output.lower() == key:
                outputs[output] = key
    return outputs


class DrillLauncher(QObject):
    def __init__(self, controller):
        super().__init__(controller)
        self.controller = controller
        self.cache = {}
        self.scan = None
        self.indexer = None
        self.progress = None
        self.session_view = None
        self._opening = QTimer(self)
        self._opening.setSingleShot(True)
        self._opening.timeout.connect(self._open_next)
        self._cancelled = False
        controller._window.closing.connect(self.cancel)

    def _status(self, message):
        self.controller._window.setBaseStatus(message)

    def start(self):
        if self.progress is not None:
            return
        view = self.controller.views[next(key for key in self.controller.views
                                         if key.name == 'book_view')]
        if self.controller.view() is not view or view.book is None:
            self._status('Open a book before starting Daily Drill.')
            return
        if view.drill_context is not None:
            self._status('Daily Drill is already open.')
            return
        outputs = direct_outputs(view.loaded_chords)
        if not outputs:
            self._status('Daily Drill needs loaded direct-output chords.')
            return
        eligible = learned_words(view.loaded_chords, view.chord_progress.all_progress())
        if not eligible:
            self._status('Daily Drill has no learned loaded chords yet.')
            return
        self.view = view
        self.original_book = view.book
        self.outputs = outputs
        self.day = date.today()
        self.storage = DrillReviewStorage(self.controller.library.user_dir)
        self.state = self.storage.load()
        previous = self.state.day_plan
        try:
            validate_plan(previous)
        except (TypeError, ValueError) as error:
            self.storage.writable = False
            self._status('Daily Drill history could not be used; the file was preserved: ' + str(error))
            return
        if previous and previous.get('day') == self.day.isoformat():
            self._open_session((), (), (), {})
            return
        self.due = select_due(self.state, eligible, eligible, {}, self.day)
        if not self.due:
            self._status('No learned chords are due for Daily Drill today.')
            return
        self._cancelled = False
        self.progress = QProgressDialog('Finding sentences in the local shelf…',
                                        'Cancel', 0, 0, self.controller._window)
        self.progress.setWindowModality(Qt.NonModal)
        self.progress.canceled.connect(self.cancel)
        self.progress.show()
        self.scan = DrillShelfScan(self.controller.library.library_paths)
        self.scan.result.connect(self._scanned)
        self.scan.failed.connect(self._failed)
        self.scan.start()

    def _scanned(self, records):
        if self._cancelled:
            return
        self._records = iter(enumerate(records))
        self._books = []
        self._opening.start(0)

    def _open_next(self):
        if self._cancelled:
            return
        try:
            item = next(self._records, None)
            if item is None:
                self.indexer = DrillIndexer(self._books, self.outputs, self.state,
                                            self.due, self.day, self.cache, self)
                self.indexer.ready.connect(self._indexed)
                self.indexer.failed.connect(self._failed)
                self.indexer.start()
                return
            index, (path, checksum) = item
            book = BookWrapper(LibraryItem(index, path, checksum))
            if book.valid:
                self._books.append(book)
            self._opening.start(0)
        except Exception as error:
            self._failed(str(error))

    def _indexed(self, result):
        if self._cancelled:
            return
        initial, reserve, missing, frequencies = result
        if not initial and not reserve:
            self._close_progress()
            self._status('No local sentences cover the due chords.')
            show_missing_words(self.controller._window, missing)
            return
        sentences = initial + reserve
        available = set().union(*(item.words for item in sentences))
        targets = set(self.due) & available
        self._open_session(sentences, targets, missing, frequencies)

    def _open_session(self, sentences, targets, missing, frequencies):
        self._close_progress()
        if self.controller.view() is not self.view or self.view.book is not self.original_book:
            self._status('Daily Drill was cancelled because the book changed.')
            return
        try:
            self.session_view = DrillSessionView(
                self.view, self.storage, self.state, sentences, targets,
                self.outputs, missing, self.day, frequencies=frequencies)
            if not self.session_view.start():
                self._status('Today’s Daily Drill is already complete.')
        except (KeyError, TypeError, ValueError, IndexError) as error:
            self.storage.writable = False
            self._status('Daily Drill history could not be used; the file was preserved: ' + str(error))

    def _failed(self, message):
        self._close_progress()
        self._status('Daily Drill could not read the local shelf: ' + message)

    def _close_progress(self):
        if self.progress is not None:
            dialog, self.progress = self.progress, None
            dialog.canceled.disconnect(self.cancel)
            dialog.close()
            dialog.deleteLater()

    def cancel(self):
        self._cancelled = True
        self._opening.stop()
        if self.scan is not None:
            self.scan.cancel()
        if self.indexer is not None:
            self.indexer.cancel()
        self._close_progress()
