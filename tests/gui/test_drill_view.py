"""The approved plan reuses BookView while isolating the original draft."""
from datetime import date

from qt import QApplication, QEvent, QKeyEvent, Qt

from retype.services.chords import Chord
from retype.services.drill_corpus import build_candidates
from retype.services.drill_review_storage import DrillReviewStorage
from retype.ui.drill_session_view import DrillSessionView


def key(console, char, timestamp):
    event = QKeyEvent(QEvent.KeyPress, ord(char.upper()), Qt.NoModifier, char)
    event.setTimestamp(timestamp)
    QApplication.sendEvent(console.edit, event)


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
    view.setChords({'it': Chord('i+t', (105, 116), output='It'),
                    'and': Chord('a+n', (97, 110), output='and')})
    console.setText('draft')
    before = (view.chapter_pos, view.persistent_pos, view.progress, console.text())
    before_hints = set(view.chords)
    clock = [0.0]
    day = date(2026, 1, 10)
    storage = DrillReviewStorage(str(tmp_path))
    session = DrillSessionView(view, storage, storage.load(), sentences,
                               {'it', 'and'}, {'It': 'it', 'and': 'and'}, day=day,
                               clock=lambda: clock[0], today=lambda: day)
    assert session.start()
    save_path = controller.library.save_abs_path
    with open(save_path, 'rb') as source:
        original_save = source.read()
    assert view.isSuccessfulChordOutput('It', 0)
    session.direct_outputs.pop('It')
    assert not view.isSuccessfulChordOutput('It', 0)
    session.direct_outputs['It'] = 'it'
    console.setText(sentences[0].text)
    assert session.session.position == 0
    view.advanceLine()
    view.nextChapter(True)
    assert session.session.position == 0
    console.clear()
    for index, char in enumerate('and '):
        key(console, char, 100 + index * 10)
    assert session.session.state.pairs == {('it', 'and'): 1}
    view.gotoCursorPosition(move=True)
    assert console.text() == 'and '
    clock[0] = 12
    session.return_to_book()
    assert (view.chapter_pos, view.persistent_pos, view.progress, console.text()) == before
    assert set(view.chords) == before_hints
    with open(save_path, 'rb') as source:
        assert source.read() == original_save
    storage = DrillReviewStorage(str(tmp_path))
    resumed = DrillSessionView(view, storage, storage.load(), (), set(),
                               {'It': 'it', 'and': 'and'}, day=day,
                               clock=lambda: clock[0], today=lambda: day)
    assert resumed.start()
    assert resumed.session.timer.elapsed == 12
    assert resumed.session.position == 0
    assert resumed.session.state.pairs == {('it', 'and'): 1}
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
        key(console, char, timestamp)
    assert resumed.session.position == 1
    assert resumed.session.state.reviews['and'].outcomes == ['hinted']
    assert resumed.session.accepted == len(sentences[0].text)
    for index in range(36):
        clock[0] += 25
        key(console, 'x', 10000 + index * 100)
    assert resumed.session.timer.elapsed == 900
    assert resumed.session.finished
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
    current_day[0] = date(2026, 1, 12)
    key(console, 'a', 15000)
    assert rollover.session.finished
    assert console.text() == ''
    assert rollover.session.state.reviews['it'].last_scored == day
    rollover.return_to_book()
