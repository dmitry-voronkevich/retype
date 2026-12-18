"""The approved plan reuses BookView while isolating the original draft."""
from datetime import date, timedelta

from qt import QApplication, QEvent, QFocusEvent, QInputMethodEvent, QKeyEvent, QTimer, Qt

from retype.services.chords import Chord
from retype.services.drill_corpus import build_candidates
from retype.services.drill_review import score
from retype.services.drill_review_storage import DrillReviewStorage
from retype.ui.drill_session_view import DrillSessionView


def key(console, char, timestamp):
    event = QKeyEvent(QEvent.KeyPress, ord(char.upper()), Qt.NoModifier, char)
    event.setTimestamp(timestamp)
    QApplication.sendEvent(console.edit, event)


def test_approved_plan_preserves_book_mistake_cleanup_when_opening_steno(controller):
    book = next(book for book in controller.library.books.values()
                if book.title == 'The Yellow Wallpaper')
    controller.loadBook(book.idn)
    view = controller.view()
    source = view.display.document().toPlainText()
    controller.console.setText('wrong')
    assert view.display.document().toPlainText() != source
    controller.showSteno()
    assert view.display.document().toPlainText() == source


def test_approved_plan_accepts_input_method_without_chord_credit(controller, tmp_path):
    book = next(book for book in controller.library.books.values()
                if book.title == 'The Yellow Wallpaper')
    chapters = ((book.checksum, book.title, index, chapter['plain'], book.author, chapter['html'])
                for index, chapter in book.drillChapters())
    sentence = next(item for item in build_candidates(chapters, {'It': 'it'})
                    if item.text.startswith('It is very seldom'))
    controller.loadBook(book.idn)
    view = controller.view()
    view.chord_progress.set_manual_override('it', True)
    view.setChords({'it': Chord('i+t', (105, 116), output='It')})
    storage = DrillReviewStorage(str(tmp_path))
    day = date.today()
    session = DrillSessionView(view, storage, storage.load(), [sentence], {'it'},
                               {'It': 'it'}, day=day, clock=lambda: 0)
    assert session.start()
    event = QInputMethodEvent()
    event.setCommitString(sentence.text)
    QApplication.sendEvent(controller.console.edit, event)
    assert session.session.finished
    assert session.session.position == 1
    assert session.session.state.reviews['it'].last_scored is None
    assert view.chord_progress.progress_for('it').successful_uses == 0
    assert session.session.accepted == 0
    session.return_to_book()


def test_approved_plan_drill_resume_and_book_draft(controller, tmp_path):
    book = next(book for book in controller.library.books.values()
                if book.title == 'The Yellow Wallpaper')
    chapters = ((book.checksum, book.title, index, chapter['plain'], book.author, chapter['html'])
                for index, chapter in book.drillChapters())
    candidates = list(build_candidates(chapters, {'It': 'it', 'and': 'and'}))
    sentences = [next(item for item in candidates
                      if item.text.startswith('It is very seldom')),
                 next(item for item in candidates
                      if item.text.startswith('A colonial mansion'))]
    controller.loadBook(book.idn)
    view = controller.view()
    console = controller.console
    view.chord_progress.set_manual_override('it', True)
    view.chord_progress.set_manual_override('and', True)
    view.setChords({'it': Chord('i+t', (105, 116), output='It'),
                    'and': Chord('a+n', (97, 110), output='and')})
    console.setText('draft')
    before = (view.chapter_pos, view.persistent_pos, view.progress, console.text())
    before_hints = set(view.chords)
    clock = [0.0]
    day = date(2026, 1, 10)
    storage = DrillReviewStorage(str(tmp_path))
    state = storage.load()
    assert score(state, 'it', day - timedelta(days=1), 'miss', 'and')
    assert storage.save(state)
    frequencies = {word: sum(item.occurrences.count(word) for item in candidates)
                   for word in ('it', 'and')}
    session = DrillSessionView(view, storage, state, sentences,
                               {'it', 'and'}, {'It': 'it', 'and': 'and'}, day=day,
                               clock=lambda: clock[0], today=lambda: day,
                               frequencies=frequencies)
    session.session.state.paces = [1]
    assert session.start()
    assert len(view.book.chapters) == 1
    assert view.display.document().toPlainText() == sentences[0].text
    save_path = controller.library.save_abs_path
    with open(save_path, 'rb') as source:
        original_save = source.read()
    assert view.isSuccessfulChordOutput('It', 0)
    assert 'It' in view._active_chord_routes
    assert 'it' not in view._active_chord_routes
    assert [hint[0] for hint in view.chord_hint_bar.upcomingHints('it It', 0)] == ['It']
    original_chords = view.loaded_chords
    view.setChords({'it': Chord('i+t', (105, 116), output='it'),
                    'and': original_chords['and']})
    assert 'It' not in view._active_chord_routes
    view.setChords(original_chords)
    assert 'It' in view._active_chord_routes
    view.chord_progress.set_manual_override('it', False)
    session._miss('it', 'and')
    assert session.session.state.reviews['it'].last_scored == day - timedelta(days=1)
    view.chord_progress.set_manual_override('it', True)
    session.sync_targets()
    session.direct_outputs.pop('It')
    assert not view.isSuccessfulChordOutput('It', 0)
    session.direct_outputs['It'] = 'it'
    console.setText(sentences[0].text)
    assert session.session.position == 0
    view.advanceLine()
    view.nextChapter(True)
    assert session.session.position == 0
    console.clear()
    for index, char in enumerate('It'):
        key(console, char, 10 + index * 10)
    assert session.observer.evidence.characters == ['I', 't']
    QApplication.sendEvent(console.edit, QFocusEvent(QEvent.FocusOut, Qt.OtherFocusReason))
    assert session.observer.evidence.characters == []
    key(console, ' ', 40)
    assert session.session.state.reviews['it'].last_scored == day - timedelta(days=1)
    console.clear()
    for index, char in enumerate('It'):
        key(console, char, 50 + index * 10)
    uses_before_pause = view.chord_progress.progress_for('it').successful_uses
    session.toggle_pause()
    received = []
    capture = received.append
    console.keyPressAboutToBeProcessed.connect(capture)
    forwarded = QKeyEvent(QEvent.KeyPress, Qt.Key_Space, Qt.NoModifier, ' ')
    QApplication.sendEvent(view.display, forwarded)
    key(console, ' ', 80)
    paused_commit = QInputMethodEvent()
    paused_commit.setCommitString(' ')
    QApplication.sendEvent(console.edit, paused_commit)
    assert console.text() == 'It'
    console.keyPressAboutToBeProcessed.disconnect(capture)
    assert received == []
    assert view.chord_progress.progress_for('it').successful_uses == uses_before_pause
    assert session.session.state.reviews['it'].last_scored == day - timedelta(days=1)
    session.toggle_pause()
    console.clear()
    for index, char in enumerate('and '):
        key(console, char, 100 + index * 10)
    assert session.session.state.pairs == {('it', 'and'): 2}
    view.gotoCursorPosition(move=True)
    assert console.text() == 'and '
    clock[0] = 12
    session.return_to_book()
    assert (view.chapter_pos, view.persistent_pos, view.progress, console.text()) == before
    assert set(view.chords) == before_hints
    console.clear()
    assert view.display.document().toPlainText() == book.chapters[before[0]]['plain']
    console.setText('draft')
    with open(save_path, 'rb') as source:
        assert source.read() == original_save
    storage = DrillReviewStorage(str(tmp_path))
    view.chord_progress.set_manual_override('it', False)
    resumed = DrillSessionView(view, storage, storage.load(), (), set(),
                               {'It': 'it', 'and': 'and'}, day=day,
                               clock=lambda: clock[0], today=lambda: day)
    assert resumed.start()
    assert 'it' not in resumed.targets
    assert 'It' not in view._active_chord_routes
    view.chord_progress.set_manual_override('it', True)
    resumed._refresh_targets()
    assert 'It' in view._active_chord_routes
    assert resumed.session.timer.elapsed == 12
    assert resumed.session.position == 0
    assert resumed.session.state.pairs == {('it', 'and'): 2}
    resumed.toggle_pause()
    clock[0] += 100
    key(console, 'x', 900)
    assert console.text() == ''
    assert resumed.session.timer.tick() == 12
    resumed.toggle_pause()
    target_start = sentences[0].text.index('and')
    timestamp = 1000
    for index, char in enumerate(sentences[0].text):
        timestamp += 10 if target_start < index < target_start + 3 else 50
        if index == len(sentences[0].text) - 1:
            event = QKeyEvent(QEvent.KeyPress, Qt.Key_Period, Qt.KeypadModifier, char)
            event.setTimestamp(timestamp)
            QApplication.sendEvent(console.edit, event)
        else:
            key(console, char, timestamp)
    assert resumed.session.position == 1
    assert len(view.book.chapters) == 2
    assert resumed.session.state.reviews['and'].outcomes == ['hinted']
    details = []
    def capture_details():
        message = QApplication.activeModalWidget()
        details.append(message.detailedText())
        message.accept()
    QTimer.singleShot(0, capture_details)
    resumed._show_details()
    assert 'it: today miss; next review 2026-01-11' in details[0]
    assert 'and: today hinted; next review 2026-01-11' in details[0]
    assert '{} usable-sentence occurrences'.format(frequencies['and']) in details[0]
    assert '{} lifetime validated uses'.format(
        view.chord_progress.progress_for('and').successful_uses) in details[0]
    assert 'it → and: 2' in details[0]
    assert resumed.session.accepted == len(sentences[0].text) - 1
    key(console, 'A', 9000)
    for index in range(36):
        clock[0] += 25
        key(console, 'x', 10000 + index * 100)
    assert resumed.session.timer.elapsed == 900
    assert resumed.session.finished
    assert resumed.session.accepted == len(sentences[0].text)
    assert resumed.session.state.paces[-1] == len(sentences[0].text) * 60 / 900
    assert console.edit.isReadOnly()
    assert resumed.session.summary()['miss'] == 1
    resumed.return_to_book()
    assert (view.chapter_pos, view.persistent_pos, view.progress, console.text()) == before
    next_day = date(2026, 1, 11)
    current_day = [next_day]
    storage = DrillReviewStorage(str(tmp_path))
    rollover = DrillSessionView(view, storage, storage.load(), sentences,
                                {'it', 'and'}, {'It': 'it', 'and': 'and'}, day=next_day,
                                clock=lambda: clock[0], today=lambda: current_day[0])
    assert rollover.start()
    for index, char in enumerate('It'):
        key(console, char, 14000 + index * 10)
    clock[0] += 31
    rollover._tick()
    key(console, ' ', 14020)
    assert rollover.session.state.reviews['it'].last_scored == day
    console.clear()
    current_day[0] = date(2026, 1, 12)
    key(console, 'a', 15000)
    assert rollover.session.finished
    assert console.text() == ''
    assert rollover.session.state.reviews['it'].last_scored == day
    rollover.return_to_book()
