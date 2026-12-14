"""The approved drill plan attributes only finalized user-edited substitutions."""
from qt import QApplication, QEvent, QKeyEvent, Qt

from retype.services.drill_book import DrillBook
from retype.services.drill_corpus import build_candidates
from retype.services.drill_input import DrillInputObserver


def test_approved_plan_observes_real_console_edits(controller):
    book = next(book for book in controller.library.books.values()
                if book.title == 'The Yellow Wallpaper')
    chapters = ((book.checksum, book.title, index, chapter['plain'], book.author, chapter['html'])
                for index, chapter in book.drillChapters())
    sentence = next(s for s in build_candidates(chapters, {'It': 'it', 'and': 'and'})
                    if s.text.startswith('It is very seldom'))
    controller.loadBook(book.idn)
    view = controller.view()
    generated = DrillBook([sentence])
    view.setBook(generated)
    console = controller.console
    observer = DrillInputObserver(console, view,
                                  {'It': 'it', 'it': 'it', 'and': 'and'}, {'it'})
    seen = []
    observer.probableMiss.connect(lambda expected, observed: seen.append((expected, observed)))
    try:
        for offset, char in enumerate('and '):
            event = QKeyEvent(QEvent.KeyPress, ord(char.upper()), Qt.NoModifier, char)
            event.setTimestamp(100 + offset * 10)
            QApplication.sendEvent(console.edit, event)
        assert console.text() == 'and '
        assert seen == [('it', 'and')]
        console.clear()
        for offset, char in enumerate('and'):
            event = QKeyEvent(QEvent.KeyPress, ord(char.upper()), Qt.NoModifier, char)
            event.setTimestamp(200 + offset * 10)
            QApplication.sendEvent(console.edit, event)
        backspace = QKeyEvent(QEvent.KeyPress, Qt.Key_Backspace, Qt.NoModifier, '')
        backspace.setTimestamp(230)
        QApplication.sendEvent(console.edit, backspace)
        for offset, char in enumerate('d '):
            event = QKeyEvent(QEvent.KeyPress, ord(char.upper()), Qt.NoModifier, char)
            event.setTimestamp(240 + offset * 10)
            QApplication.sendEvent(console.edit, event)
        assert seen == [('it', 'and')]
        console.clear()
        for offset, char in enumerate('zzz and '):
            event = QKeyEvent(QEvent.KeyPress, ord(char.upper()), Qt.NoModifier, char)
            event.setTimestamp(270 + offset * 10)
            QApplication.sendEvent(console.edit, event)
        assert seen == [('it', 'and')]
        console.clear()
        console.setText('and ')
        assert seen == [('it', 'and')]
        console.clear()
        for offset, char in enumerate('it '):
            event = QKeyEvent(QEvent.KeyPress, ord(char.upper()), Qt.NoModifier, char)
            event.setTimestamp(300 + offset * 10)
            QApplication.sendEvent(console.edit, event)
        assert seen == [('it', 'and')]
    finally:
        observer.close()
        generated.dirty = False
