"""Drill-only routing for the existing BookView and console."""
from datetime import date
from statistics import median
from time import monotonic

from qt import (QEvent, QHBoxLayout, QLabel, QMessageBox, QObject, QPushButton,
                QTimer, Qt, QVBoxLayout, QWidget, pyqtSignal)

from retype.console.highlighting_service import CharacterMatch, classifyCharacter
from retype.extras.space import nrspacerstrip

from retype.services.chord_detection import ValidatedChord
from retype.services.chords import WORD_RE
from retype.services.drill_book import DrillBook
from retype.services.drill_input import DrillInputObserver, direct_outputs
from retype.services.drill_session import DrillSession
from retype.services.drill_timer import LIMIT_SECONDS


def show_missing_words(parent, words, incomplete=False):
    text = ('{} due words were not found in readable sources.'.format(len(words)) if incomplete
            else '{} due words have no local sentence.'.format(len(words)))
    title = 'Words not found in readable sources' if incomplete else 'Unavailable drill words'
    message = QMessageBox(QMessageBox.Information, title, text, parent=parent)
    message.setDetailedText('\n'.join(sorted(words)))
    message.exec()


class DrillSessionView(QObject):
    closed = pyqtSignal()

    def __init__(self, view, storage, state, sentences, targets, direct_outputs,
                 missing=(), day=None, clock=monotonic, frequencies=None,
                 today=date.today, incomplete=False):
        super().__init__(view)
        self.view = view
        self.console = view._console
        self.storage = storage
        self.day = day or today()
        self.today = today
        self.direct_outputs = dict(direct_outputs)
        self._loaded_chords = None
        self._output_keys = set()
        self.session = DrillSession(storage, state, self.day, sentences, targets,
                                    clock, missing, frequencies, incomplete)
        self.missing = self.session.missing
        self.targets = self.session.targets
        self.observer = None
        self._last_offer = None
        self._typing_positions = set()
        self._pending_forward = None
        self._warning = 'Review history could not be saved' if storage.error else ''
        self._rolled_over = False
        self._old = None
        self._controls = None
        self._timer = QTimer(self)
        self._timer.setInterval(250)
        self._timer.timeout.connect(self._tick)

    def start(self):
        if self.view.drill_context is not None or self.session.finished or \
           self.session.position >= len(self.session.sentences):
            return False
        if self.view.book is not None:
            self.view.maybeSave()
        view = self.view
        cursor = self.console.textCursor()
        self._old_view = view._controller.view()
        self._old = (view.book, {'chapter_pos': view.chapter_pos,
                                 'persistent_pos': view.persistent_pos,
                                 'progress': view.progress},
                     view.viewed_chapter_pos, self.console.text(),
                     cursor.position(), cursor.anchor(), self.console.edit.isReadOnly())
        self._create_controls()
        self._back_action = view.actions['BookView.switchToShelves']['action']
        self._back_text = self._back_action.text()
        self._back_action.setText('Return to book' if self._old_view is view else 'Return to shelf')
        if self._old_view is not view:
            view._controller.setView(view)
        view.drill_context = self
        budget = 15 * (median(self.session.state.paces) if self.session.state.paces else 180)
        initial = 0
        length = 0
        for sentence in self.session.sentences:
            if length >= budget and initial > self.session.position:
                break
            initial += 1
            length += len(sentence.text)
        book = DrillBook(self.session.sentences[:initial])
        lengths = [len(item.text) for item in book.sentences]
        progress = sum(lengths[:self.session.position]) * 100 / sum(lengths)
        view.setBook(book, {'chapter_pos': self.session.position,
                            'persistent_pos': 0, 'progress': progress})
        self.console.edit.setReadOnly(False)
        self.console.edit.input_guard = self._guard_input
        self.console.keyPressAboutToBeProcessed.connect(self._input)
        self.observer = DrillInputObserver(self.console, view, self.direct_outputs,
                                           self.targets, self)
        self.observer.probableMiss.connect(self._miss)
        view.stats_dock.validatedChordDetected.connect(self._validated)
        self.console.textChanged.connect(self._offer_current)
        self.console.textEdited.connect(self._record_input)
        self.console.edit.installEventFilter(self)
        self._offer_current()
        self._timer.start()
        self._refresh()
        return True

    def _create_controls(self):
        self._controls = QWidget(self.view)
        layout = QVBoxLayout(self._controls)
        layout.setContentsMargins(4, 2, 4, 2)
        self._label = QLabel(self._controls)
        self._label.setTextFormat(Qt.PlainText)
        self._label.setWordWrap(True)
        layout.addWidget(self._label)
        buttons = QHBoxLayout()
        self._pause_button = QPushButton('Pause', self._controls)
        self._pause_button.clicked.connect(self.toggle_pause)
        buttons.addWidget(self._pause_button)
        details = QPushButton('Review details', self._controls)
        details.clicked.connect(self._show_details)
        buttons.addWidget(details)
        if self.missing:
            unavailable = QPushButton('Words not found' if self.session.incomplete else
                                      'Unavailable words', self._controls)
            unavailable.clicked.connect(self._show_missing)
            buttons.addWidget(unavailable)
        buttons.addStretch()
        layout.addLayout(buttons)
        self.view.layout_.addWidget(self._controls)

    def _reset_detection(self):
        self.view.stats_dock._resetDetectionContext()
        if self.observer is not None:
            self.observer.evidence.reset()

    def eventFilter(self, watched, event):
        if watched is self.console.edit and event.type() == QEvent.FocusOut:
            self.session.timer.focus_lost()
            self._reset_detection()
            self.checkpoint()
        return super().eventFilter(watched, event)

    def sync_targets(self):
        if self._loaded_chords is not self.view.loaded_chords:
            self._loaded_chords = self.view.loaded_chords
            outputs = direct_outputs(self._loaded_chords)
            self._output_keys = set(outputs.values())
        else:
            outputs = self.direct_outputs
        eligible = {word for word in self.session.targets
                    if self.view.chord_progress.progress_for(word).is_mastered}
        targets = self.session.targets & eligible & self._output_keys
        changed = outputs != self.direct_outputs or targets != self.targets
        self.direct_outputs = outputs
        self.targets = frozenset(targets)
        if self.observer is not None and changed:
            self.observer.direct_outputs = dict(outputs)
            self.observer.targets = set(targets)
            self.observer.evidence.direct_outputs = dict(outputs)
            self.observer.evidence.reset()
        return changed

    def _refresh_targets(self):
        if self.sync_targets():
            self.view._refreshChordExposure(self.view._currentChapterText())
            self.view.applyChordHighlighting()

    def _tick_timer(self):
        active = self.session.timer.active
        elapsed = self.session.timer.tick()
        if active and not self.session.timer.active:
            self._reset_detection()
        return elapsed

    def _guard_input(self, event):
        self._refresh_targets()
        if self.today() != self.day and not self.session.finished:
            self._rolled_over = True
            self.finish()
        if not self.session.finished and self._tick_timer() >= LIMIT_SECONDS:
            self.finish()
        if self.session.finished or self.session.timer.paused:
            return False
        if hasattr(event, 'commitString') and event.commitString():
            return self.session.timer.input()
        return True

    def _input(self, event):
        self._pending_forward = None
        if self.today() != self.day and not self.session.finished:
            self._rolled_over = True
            self.finish()
        if self.session.finished:
            self.console.edit.setReadOnly(True)
            return
        output = event.text()
        allowed = event.modifiers() in (Qt.NoModifier, Qt.ShiftModifier)
        if output and len(output) == 1 and output.isprintable() and allowed:
            if not self.session.timer.input():
                self.console.edit.setReadOnly(True)
                if self.session.timer.finished:
                    self.finish()
                return
            text = self.console.text()
            cursor = self.console.textCursor()
            line = self.view.current_line
            service = self.console.highlighting_service
            if not cursor.hasSelection() and cursor.position() == len(text) and \
               self.view.persistent_pos is not None and \
               self.view.cursor_pos == self.view.persistent_pos + len(text) and \
               len(text) < len(line) and classifyCharacter(
                   output, line[len(text)], service.ignore_capital_letters) != \
               CharacterMatch.DIFFERENT:
                self._pending_forward = (self.session.position,
                                         self.view.cursor_pos, text + output)

    def _record_input(self, text):
        pending = self._pending_forward
        if pending and self.console.edit._user_key_event is not None and \
           pending[0] == self.session.position and text == pending[2]:
            self._typing_positions.add(pending[1])
            self._pending_forward = None

    def allow_advance(self):
        event = self.console.edit._user_key_event
        if self.today() != self.day or self.session.finished or self.session.timer.paused or \
           self.console.edit.isReadOnly() or self.session.timer.tick() >= LIMIT_SECONDS:
            return False
        if event is None and not self.console.edit._user_input_method:
            return False
        book = self.view.book
        service = self.console.highlighting_service
        if self.session.position == len(book.chapters) - 1 and \
           len(book.chapters) < len(self.session.sentences) and \
           (service._stringsMatch(self.console.text(), self.view.current_line) or
            service._stringsMatch(self.console.text(), nrspacerstrip(self.view.current_line))):
            sentence = self.session.sentences[len(book.chapters)]
            book.append(sentence)
            self.view.chapter_lens.append(len(sentence.text))
            self.view.total_len += len(sentence.text)
        return True

    def _tick(self):
        if self.today() != self.day and not self.session.finished:
            self._rolled_over = True
            self.finish()
        self._tick_timer()
        if self.session.timer.finished and not self.session.finished:
            self.finish()
        self._refresh()

    def _refresh(self):
        if self._controls is None:
            return
        remaining = max(0, int(LIMIT_SECONDS) - int(self.session.timer.elapsed))
        if self.session.finished or self.session.position >= len(self.session.sentences):
            summary = self.session.summary()
            text = ('Daily Drill complete · {completed_sentences} sentences · '
                    '{clean} clean · {hinted} helped · {miss} probable misses · '
                    '{unscored} unscored · {remaining_due} still due'.format(**summary))
        else:
            sentence = self.session.sentences[self.session.position]
            text = ('Daily Drill · {:02d}:{:02d} remaining · {} · {} · chapter {}'.format(
                remaining // 60, remaining % 60, sentence.title, sentence.author,
                sentence.chapter + 1))
        if self._rolled_over:
            text += ' · The local day changed'
        if self.missing:
            text += (' · {} words not found in readable sources' if self.session.incomplete else
                     ' · {} words have no sentence').format(len(self.missing))
        if self.session.incomplete:
            text += ' · Some sources could not be read'
        if self._warning:
            text += ' · ' + self._warning
        self._label.setText(text)

    def _show_missing(self):
        show_missing_words(self.view, self.missing, self.session.incomplete)

    def _show_details(self):
        lines = []
        for word in sorted(self.session.targets):
            review = self.session.state.reviews.get(word)
            uses = self.view.chord_progress.progress_for(word).successful_uses
            frequency = self.session.frequencies.get(word, 0)
            outcomes = ', '.join(review.outcomes) if review and review.outcomes else 'none'
            today = review.outcomes[-1] if review and review.last_scored == self.day and \
                review.outcomes else 'unscored'
            due = review.due.isoformat() if review and review.due else 'due now'
            lines.append('{}: today {}; next review {}; {} usable-sentence occurrences; '
                         '{} lifetime validated uses; recent outcomes: {}'.format(
                             word, today, due, frequency, uses, outcomes))
        if self.session.state.pairs:
            lines.append('\nProbable substitutions:')
            lines.extend('{} → {}: {}'.format(expected, observed, count)
                         for (expected, observed), count in
                         sorted(self.session.state.pairs.items()))
        message = QMessageBox(QMessageBox.Information, 'Daily Drill review details',
                              'Counts describe observed outputs, not physical chords.',
                              parent=self.view)
        message.setDetailedText('\n'.join(lines))
        message.exec()

    def _offer_current(self, *_):
        self._refresh_targets()
        if self.session.finished or self.today() != self.day or \
           self.view.cursor_pos is None:
            return
        for match in WORD_RE.finditer(self.view.tobetyped):
            if match.start() == self.view.cursor_pos:
                key = self.direct_outputs.get(match.group())
                marker = (self.session.position, match.start(), key)
                if key in self.targets and marker != self._last_offer:
                    self._last_offer = marker
                    if not self.session.offer(key) and self.storage.error:
                        self._save_warning()
                return
            if match.start() > self.view.cursor_pos:
                return

    def _validated(self, result):
        self._refresh_targets()
        if self.today() != self.day or self.session.finished or self.session.timer.paused:
            return
        if isinstance(result, ValidatedChord) and \
           self.direct_outputs.get(result.word) == result.dictionary_key and \
           result.dictionary_key in self.targets:
            if not self.session.grade(result.dictionary_key, 'hinted') and \
               self.storage.error:
                self._save_warning()

    def _miss(self, expected, observed):
        self._refresh_targets()
        if expected not in self.targets:
            return
        if self.today() != self.day or self.session.finished or self.session.timer.paused:
            return
        if not self.session.grade(expected, 'miss', observed) and self.storage.error:
            self._save_warning()

    def _save_warning(self):
        self._warning = 'Review history could not be saved'
        self._refresh()

    def checkpoint(self):
        if not self.session.checkpoint():
            self._save_warning()

    def sentence_completed(self):
        self._record_input(self.console.text())
        if self.session.position < len(self.session.sentences):
            if not self.session.complete_sentence(len(self._typing_positions)) and \
               self.storage.error:
                self._save_warning()
        self._typing_positions.clear()
        self._pending_forward = None
        self._last_offer = None
        if self.observer is not None:
            self.observer.evidence.reset()

    def chapter_ready(self):
        if self.observer is not None:
            self.observer.evidence.reset()
        self._offer_current()
        self._refresh()

    def toggle_pause(self):
        if self.session.finished:
            return
        if self.session.timer.paused:
            self.session.timer.resume()
            self.console.edit.setReadOnly(False)
            self._pause_button.setText('Pause')
            self.console.edit.setFocus()
        else:
            self.session.timer.pause()
            self._reset_detection()
            self.console.edit.setReadOnly(True)
            self._pause_button.setText('Resume')
            self.checkpoint()
        self._refresh()

    def finish(self):
        self._reset_detection()
        if not self.session.finished:
            self.session.accepted += len(self._typing_positions)
            self._typing_positions.clear()
            if not self.session.finish() and self.storage.error:
                self._save_warning()
        self.console.edit.setReadOnly(True)
        self._pause_button.setEnabled(False)
        self._timer.stop()
        self._refresh()

    def return_to_book(self):
        self.session.timer.pause()
        self.checkpoint()
        self._timer.stop()
        self.console.edit.removeEventFilter(self)
        self.console.edit.input_guard = None
        self.console.keyPressAboutToBeProcessed.disconnect(self._input)
        self.console.textChanged.disconnect(self._offer_current)
        self.console.textEdited.disconnect(self._record_input)
        self.view.stats_dock.validatedChordDetected.disconnect(self._validated)
        if self.observer is not None:
            self.observer.close()
            self.observer = None
        book, saved, viewed, draft, position, anchor, read_only = self._old
        self.view.drill_context = None
        self._back_action.setText(self._back_text)
        if book is not None:
            self.view.setBook(book, saved)
            if viewed != saved['chapter_pos']:
                self.view.setChapter(viewed)
        else:
            self.view.book = None
            self.view.setSource({'html': '', 'plain': '', 'images': []})
            self.view._cursor = self.view.display.textCursor()
            self.view.display.setCursor(self.view._cursor)
            self.view.mistake_cursor = self.view.display.textCursor()
            self.view.chapter_pos = self.view.line_pos = None
            self.view.cursor_pos = self.view.persistent_pos = None
            self.view.progress = self.view.chapter_lens = self.view.total_len = None
            self.view.viewed_chapter_pos = 0
            self.view.tobetyped = self.view.current_line = ''
            self.view.tobetyped_list = []
            self.view.modeline.update_(title='No book loaded', path='',
                                       cursor_pos=0, line_pos=0, chap_pos=0,
                                       viewed_chap_pos=0, chap_total=0, progress=0)
            self.view.updateChordHints()
            self.view.updateToolbarActions()
        if self._old_view is not self.view:
            self.view._controller.setView(self._old_view)
        self.console.edit.setReadOnly(read_only)
        self.console.setText(draft)
        cursor = self.console.textCursor()
        cursor.setPosition(anchor)
        cursor.setPosition(position, cursor.KeepAnchor)
        self.console.setTextCursor(cursor)
        self.view.layout_.removeWidget(self._controls)
        self._controls.deleteLater()
        self._controls = None
        self.closed.emit()
        self.deleteLater()
