"""Incremental Qt-thread extraction and worker-thread drill selection."""
from copy import deepcopy
from threading import Event

from qt import QObject, QThread, QTimer, pyqtSignal

from retype.services.drill_corpus import build_candidates, select_sentences
from retype.services.drill_session import recent_contexts


class _IndexWorker(QThread):
    result = pyqtSignal(object)
    failed = pyqtSignal(str)

    def __init__(self, records, cached, outputs, state, eligible, day, cancel):
        super().__init__()
        self.records = records
        self.cached = cached
        self.outputs = outputs
        self.state = state
        self.eligible = eligible
        self.day = day
        self.cancelled = cancel

    def run(self):
        try:
            indexed = dict(self.cached)
            errors = []
            for checksum, chapters in self.records.items():
                if self.cancelled.is_set():
                    return
                candidates = []
                try:
                    for chapter in chapters:
                        if self.cancelled.is_set():
                            return
                        candidates.extend(build_candidates(
                            (chapter,), self.outputs, self.cancelled.is_set))
                except InterruptedError:
                    raise
                except Exception as error:
                    errors.append(str(error))
                    continue
                indexed[checksum] = candidates
            if self.cancelled.is_set():
                return
            candidates = [item for group in indexed.values() for item in group]
            result = select_sentences(self.state, self.eligible, candidates,
                                      self.day, self.cancelled.is_set,
                                      recent_contexts(self.state.day_plan))
            if not self.cancelled.is_set():
                self.result.emit((indexed, result, errors))
        except InterruptedError:
            return
        except Exception as error:
            self.failed.emit(str(error))


class DrillIndexer(QObject):
    ready = pyqtSignal(object)
    failed = pyqtSignal(str)
    finished = pyqtSignal()

    def __init__(self, books, outputs, state, eligible, day, cache=None, parent=None):
        super().__init__(parent)
        self.books = iter(books)
        self.outputs = dict(outputs)
        self.state = deepcopy(state)
        self.eligible = set(eligible)
        self.day = day
        self.cache = cache if cache is not None else {}
        self.cache_key = tuple(sorted(self.outputs.items()))
        self.records = {}
        self.cached = {}
        self._current = None
        self._chapters = None
        self._cancelled = Event()
        self._worker = None
        self.errors = []
        self._finished = False
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._extract)

    def start(self):
        self._timer.start(0)

    def cancel(self):
        self._cancelled.set()
        self._timer.stop()
        if self._worker is None:
            self._finish()

    def _finish(self):
        if not self._finished:
            self._finished = True
            self.finished.emit()

    def _extract(self):
        if self._cancelled.is_set():
            return
        try:
            if self._chapters is None:
                book = next(self.books, None)
                if book is None:
                    self._start_worker()
                    return
                cached = self.cache.get((book.checksum, self.cache_key))
                if cached is not None:
                    self.cached[book.checksum] = cached
                    self._timer.start(0)
                    return
                self._current = book
                self.records[book.checksum] = []
                self._chapters = iter(book.drillChapters())
            item = next(self._chapters, None)
            if item is None:
                self._chapters = None
                self._current = None
            else:
                index, chapter = item
                book = self._current
                self.records[book.checksum].append((
                    book.checksum, book.title, index, chapter['plain'],
                    book.author, chapter['html']))
            self._timer.start(0)
        except Exception as error:
            self.errors.append(str(error))
            if self._current is not None:
                self.records.pop(self._current.checksum, None)
            self._current = None
            self._chapters = None
            self._timer.start(0)

    def _start_worker(self):
        worker = self._worker = _IndexWorker(
            self.records, self.cached, self.outputs, self.state,
            self.eligible, self.day, self._cancelled)
        worker.result.connect(self._complete)
        worker.failed.connect(self.failed)
        worker.finished.connect(self._finish)
        worker.finished.connect(worker.deleteLater)
        worker.start()

    def _complete(self, payload):
        if self._cancelled.is_set():
            return
        indexed, result, errors = payload
        self.errors.extend(errors)
        for checksum, candidates in indexed.items():
            self.cache[(checksum, self.cache_key)] = candidates
        self.ready.emit(result)
