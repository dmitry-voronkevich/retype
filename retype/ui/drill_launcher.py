"""Prepare a Daily Drill from the local shelf and open it in BookView."""
from datetime import date
from types import SimpleNamespace

from qt import QObject, QProgressDialog, QTimer, Qt

from retype.controllers.library import BookWrapper, LibraryItem
from retype.services.drill_input import direct_outputs
from retype.services.drill_indexer import DrillIndexer
from retype.services.drill_review import learned_words, select_due
from retype.services.drill_review_storage import DrillReviewStorage
from retype.services.drill_session import validate_plan
from retype.services.drill_shelf import DrillShelfScan
from retype.ui.drill_session_view import DrillSessionView, show_missing_words


class DrillLauncher(QObject):
    def __init__(self, controller):
        super().__init__(controller)
        self.controller = controller
        self.cache = {}
        self.scan = None
        self.indexer = None
        self.progress = None
        self.session_view = None
        self._jobs = set()
        self._incomplete = False
        self._opening = QTimer(self)
        self._opening.setSingleShot(True)
        self._opening.timeout.connect(self._open_next)
        self._cancelled = False
        self._close_pending = False
        controller._window.close_guard = self._allow_close
        controller._window.closing.connect(self.cancel)

    def _status(self, message):
        self.controller._window.setBaseStatus(message)

    def start(self):
        if self.progress is not None:
            return
        view = self.controller.views[next(key for key in self.controller.views
                                         if key.name == 'book_view')]
        shelf = self.controller.views[next(key for key in self.controller.views
                                          if key.name == 'shelf_view')]
        if self.controller.view() not in (view, shelf):
            self._status('Open the shelf or a book before starting Daily Drill.')
            return
        if view.drill_context is not None:
            self._status('Daily Drill is already open.')
            return
        outputs = direct_outputs(view.loaded_chords)
        if not outputs:
            self._status('Daily Drill needs loaded direct-output chords.')
            return
        eligible = learned_words(view.loaded_chords, view.chord_progress.all_progress()) & \
            set(outputs.values())
        if not eligible:
            self._status('Daily Drill has no learned loaded chords yet.')
            return
        self.view = view
        self.original_book = view.book
        self.original_view = self.controller.view()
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
            if not set(previous['targets']) & eligible:
                self._status('No saved Daily Drill targets are currently learned and loaded.')
                return
            self._open_session((), (), (), {})
            return
        self.due = select_due(self.state, eligible, eligible, {}, self.day)
        if not self.due:
            self._status('No learned chords are due for Daily Drill today.')
            return
        self._cancelled = False
        self._incomplete = False
        self.progress = QProgressDialog('Finding sentences in the local shelf…',
                                        'Cancel', 0, 0, self.controller._window)
        self.progress.setWindowModality(Qt.NonModal)
        self.progress.canceled.connect(self.cancel)
        self.progress.show()
        cache_key = tuple(sorted(self.outputs.items()))
        cached = {checksum for checksum, outputs in self.cache if outputs == cache_key}
        self.scan = scan = DrillShelfScan(self.controller.library.library_paths, cached)
        self._jobs.add(scan)
        scan.result.connect(lambda records: self._scanned(scan, records))
        scan.failed.connect(lambda error: self._failed(error) if self.scan is scan else None)
        scan.finished.connect(lambda: self._release_job(scan))
        scan.start()

    def _release_job(self, job):
        self._jobs.discard(job)
        if self.scan is job:
            self.scan = None
        if self.indexer is job:
            self.indexer = None
        job.deleteLater()
        if self._close_pending and not self._jobs:
            self._close_pending = False
            QTimer.singleShot(0, self.controller.quit)

    def _scanned(self, scan, records):
        if self._cancelled or self.scan is not scan:
            return
        self._incomplete = bool(scan.errors)
        self._parsed_books = scan.books
        cache_key = tuple(sorted(self.outputs.items()))
        checksums = {checksum for _, checksum in records}
        for key in list(self.cache):
            if key[0] not in checksums or key[1] != cache_key:
                del self.cache[key]
        self._records = iter(enumerate(records))
        self._books = []
        self._opening.start(0)

    def _open_next(self):
        if self._cancelled:
            return
        try:
            item = next(self._records, None)
            if item is None:
                self.indexer = indexer = DrillIndexer(self._books, self.outputs, self.state,
                                                       self.due, self.day, self.cache, self)
                self._jobs.add(indexer)
                indexer.ready.connect(lambda result: self._indexed(indexer, result))
                indexer.failed.connect(lambda error: self._failed(error) if self.indexer is indexer else None)
                indexer.finished.connect(lambda: self._release_job(indexer))
                indexer.start()
                return
            index, (path, checksum) = item
            if (checksum, tuple(sorted(self.outputs.items()))) in self.cache:
                self._books.append(SimpleNamespace(checksum=checksum))
            else:
                try:
                    book = BookWrapper(LibraryItem(index, path, checksum),
                                       parsed_book=self._parsed_books.pop(checksum))
                    if book.valid:
                        self._books.append(book)
                    else:
                        self._incomplete = True
                except Exception:
                    self._incomplete = True
            self._opening.start(0)
        except Exception as error:
            self._failed(str(error))

    def _indexed(self, indexer, result):
        if self._cancelled or self.indexer is not indexer:
            return
        self._incomplete = self._incomplete or bool(indexer.errors)
        self._books = []
        self._records = None
        self._parsed_books = {}
        initial, reserve, missing, frequencies = result
        if not initial and not reserve:
            self._close_progress()
            self._status('No readable local sentences cover the due chords.' if self._incomplete
                         else 'No local sentences cover the due chords.')
            show_missing_words(self.controller._window, missing, self._incomplete)
            return
        sentences = initial + reserve
        available = set().union(*(item.words for item in sentences))
        targets = set(self.due) & available
        self._open_session(sentences, targets, missing, frequencies)

    def _open_session(self, sentences, targets, missing, frequencies):
        self._close_progress()
        if self.controller.view() is not self.original_view or self.view.book is not self.original_book:
            self._status('Daily Drill was cancelled because the view changed.')
            return
        try:
            self.session_view = DrillSessionView(
                self.view, self.storage, self.state, sentences, targets,
                self.outputs, missing, self.day, frequencies=frequencies,
                incomplete=self._incomplete)
            self.session_view.closed.connect(self._session_closed)
            if not self.session_view.start():
                self.session_view.deleteLater()
                self.session_view = None
                self._status('Today’s Daily Drill is already complete.')
        except (KeyError, TypeError, ValueError, IndexError) as error:
            self.storage.writable = False
            self._status('Daily Drill history could not be used; the file was preserved: ' + str(error))

    def _session_closed(self):
        self.session_view = None

    def _failed(self, message):
        self._close_progress()
        self._status('Daily Drill could not read the local shelf: ' + message)

    def _close_progress(self):
        if self.progress is not None:
            dialog, self.progress = self.progress, None
            dialog.canceled.disconnect(self.cancel)
            dialog.close()
            dialog.deleteLater()

    def _allow_close(self):
        if not self._jobs:
            return True
        self._close_pending = True
        self.cancel()
        return False

    def cancel(self):
        self._cancelled = True
        self._opening.stop()
        self._books = []
        self._records = None
        self._parsed_books = {}
        if self.scan is not None:
            self.scan.cancel()
        if self.indexer is not None:
            self.indexer.cancel()
        self._close_progress()
