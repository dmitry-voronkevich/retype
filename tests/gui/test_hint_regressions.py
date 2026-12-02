"""User-path regressions for hint layout, routes, selectors and settings."""
import cProfile
import os
import pstats

from qt import QApplication, QEvent, QKeyEvent, QTextDocument, Qt

from retype.services.chords import build_chords
from retype.ui.chord_hint_bar import ChordHintBar


def plain(bar):
    doc = QTextDocument()
    doc.setHtml(bar.hints_label.text())
    return doc.toPlainText()


def test_hint_columns_flow_left_to_right_and_wrap(qtbot):
    bar = ChordHintBar({'one': 'o+n', 'two': 't+w', 'three': 't+h', 'four': 'f+r'})
    qtbot.addWidget(bar)
    bar.resize(1200, 200)
    bar.show()
    bar.update_('one two three four', 0)
    doc = QTextDocument()
    doc.setDefaultFont(bar.hints_label.font())
    doc.setHtml(bar.hints_label.text())
    doc.setTextWidth(1200)
    def position(word):
        cursor = doc.find(word)
        return doc.documentLayout().blockBoundingRect(cursor.block()).topLeft()
    first, second = position('one'), position('two')
    assert second.x() > first.x()
    assert second.y() == first.y()
    bar.resize(140, 500)
    QApplication.processEvents()
    doc.setHtml(bar.hints_label.text())
    doc.setTextWidth(140)
    assert all(word in doc.toPlainText() for word in ('one', 'two', 'three', 'four'))
    assert position('two').y() > position('one').y()


def test_direct_alternatives_work_when_modifier_learning_off(make_controller, qtbot):
    controller = make_controller(config={'learn_chord_modifiers': False,
                                         'adaptive_chord_lessons': False})
    controller.loadBook(0)
    view = controller.view()
    raw = [(list(map(ord, keys)), list(map(ord, word)))
           for keys, word in [('and', 'and'), ('kf', 'and')]]
    view.setChords(build_chords(raw, []))
    bar = view.chord_hint_bar
    bar.update_('and', 0)
    assert '▾1' in plain(bar)
    assert 'Actions: ▾1' in plain(bar)
    edit = controller.console.edit
    qtbot.keyPress(edit, Qt.Key_Alt)
    assert 'k+f' in plain(bar) and 'a+n+d' in plain(bar)
    qtbot.keyRelease(edit, Qt.Key_Alt)
    assert '▾1' in plain(bar)
    # Hidden book views must detach their application-wide event filter, and
    # reattach it when the user returns to the book.
    view.hide()
    qtbot.keyPress(edit, Qt.Key_Alt)
    assert not bar._alt_held
    qtbot.keyRelease(edit, Qt.Key_Alt)
    view.show()
    qtbot.keyPress(edit, Qt.Key_Alt)
    assert 'a+n+d' in plain(bar)
    qtbot.keyRelease(edit, Qt.Key_Alt)


def test_option_four_native_character_is_consumed(make_controller, qtbot, monkeypatch):
    import retype.ui.book_view as book_view
    monkeypatch.setattr(book_view, '_is_macos', lambda: True, raising=False)
    controller = make_controller(config={'learn_chord_modifiers': True,
                                         'adaptive_chord_lessons': False})
    controller.loadBook(0)
    view = controller.view()
    view.setChords({'did': 'd+i', 'do': 'd+o'})
    view.chord_hint_bar.update_('did did did did', 0)
    edit = controller.console.edit
    before = controller.console.text()
    qtbot.keyPress(edit, Qt.Key_Alt)
    # macOS native virtual key 21 is the physical 4 key; Option can translate
    # the Qt key/text into a composed character instead of Qt.Key_4.
    for kind in (QEvent.KeyPress, QEvent.KeyRelease):
        event = QKeyEvent(kind, Qt.Key_Ograve, Qt.AltModifier, 21, 21, 0, 'Ò')
        QApplication.sendEvent(edit, event)
        if kind == QEvent.KeyPress:
            assert 'Routes for hint 4' in plain(view.chord_hint_bar)
    qtbot.keyRelease(edit, Qt.Key_Alt)
    assert controller.console.text() == before


def test_settings_save_and_reopen_do_not_rebuild_unchanged_data(make_controller, monkeypatch):
    controller = make_controller(config={'learn_chord_modifiers': True,
                                         'load_chords_on_startup': False})
    controller.loadBook(0)
    view = controller.view()
    # A large device dictionary makes wasteful full-table work visible in a
    # profile, while spies assert the performance property without timing gates.
    view.setChords({f'word{i}': f'w+{i}' for i in range(2000)})
    dialog = controller.customisation_dialog
    section = dialog.chord_mastery
    section.refresh()
    first_item = section.table.item(0, 1)
    calls = []
    original = view._refreshChordExposure
    def exposure(*args, **kwargs):
        calls.append('exposure')
        return original(*args, **kwargs)
    monkeypatch.setattr(view, '_refreshChordExposure', exposure)
    profile = cProfile.Profile()
    profile.enable()
    dialog.accept()
    dialog.show()
    QApplication.processEvents()
    dialog.hide()
    profile.disable()
    profile_path = os.environ.get('RETYPE_PROFILE_PATH')
    if profile_path:
        with open(profile_path, 'w') as output:
            pstats.Stats(profile, stream=output).sort_stats('cumulative').print_stats(50)
    assert calls == []
    assert section.table.item(0, 1) is first_item
    section.markMastered('word1')
    assert section.table.item(0, 1).text() == 'word1'
    assert 'Mastered' in section.table.item(0, 3).text()
    assert section.table.item(0, 1) is not first_item
    view.setAdaptiveChordLessonLimit(view.adaptive_chord_lesson_limit + 1)
    assert calls == ['exposure']
