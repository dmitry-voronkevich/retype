"""Modifier keycaps, positional route markers, and selection lifecycle."""
import pytest
from qt import QApplication, QEvent, QKeyEvent, QTextDocument, Qt

from retype.services.chord_modifiers import ChordModifier, ChordRoute
from retype.ui.chord_hint_bar import ACTIONS, ChordHintBar


def text(bar):
    document = QTextDocument()
    document.setHtml(bar.hints_label.text())
    return document.toPlainText()


@pytest.fixture
def bar(qtbot):
    widget = ChordHintBar({'x': 'x'})
    qtbot.addWidget(widget)
    routes = {
        'single': (ChordRoute('single', 's'),),
        'did': (ChordRoute('did', 'd+i'),
                ChordRoute('do', 'd+o', ChordModifier.PAST)),
        'had': (ChordRoute('has', 'h+s', ChordModifier.PAST),
                ChordRoute('have', 'h+v', ChordModifier.PAST)),
    }
    widget.setChords({'x': 'x'}, routes)
    widget.update_('unknown single did did had', 0)
    widget.show()
    return widget


def test_markers_count_visible_positions_and_repeated_words(bar):
    visible = text(bar)
    assert 'single → s' in visible
    assert 'did → d+i ▾2' in visible
    assert 'did → d+i ▾3' in visible
    assert 'had → h+s | [L←] ▾4' in visible
    assert 'Actions: [L←]' in visible
    assert '▾1' not in visible
    description = bar.hints_label.accessibleDescription()
    assert 'Hint 2, did' in description and 'hold Alt+2 or Alt+T' in description
    assert 'Hint 3, did' in description and 'hold Alt+3' in description
    did_description = description.split('Hint 2, did')[1].split('Hint 3')[0]
    assert 'device order' not in did_description
    assert 'left pinky left' not in did_description
    bar.setAltHeld(True)
    assert 'Hint 1 has no alternative routes' in bar.hints_label.accessibleDescription()
    for index in (2, 3, 4):
        bar.setSelector(index, index, True)
        assert f'Routes for hint {index}' in text(bar)
        bar.setSelector(index, index, False)
    bar.setAltHeld(False)
    assert text(bar) == visible


@pytest.mark.parametrize('modifier', list(ChordModifier))
def test_action_keycaps_have_plain_language_and_fallback(bar, modifier, monkeypatch):
    glyph, fallback, spoken = ACTIONS[modifier]
    cap, description = bar._action(modifier)
    assert cap == f'[{glyph}]'
    assert description == spoken
    class MissingGlyphs:
        def inFont(self, character):
            return False
    monkeypatch.setattr(bar.hints_label, 'fontMetrics', lambda: MissingGlyphs())
    assert bar._action(modifier) == (f'[{fallback}]', spoken)


def test_narrow_panel_wraps_without_losing_markers_or_legends(bar):
    bar.resize(160, 500)
    document = QTextDocument()
    document.setDefaultFont(bar.hints_label.font())
    document.setHtml(bar.hints_label.text())
    document.setTextWidth(140)
    assert document.size().height() > document.defaultFont().pointSize() * 4
    assert all(marker in document.toPlainText() for marker in ('▾2', '▾3', '▾4'))
    assert 'Alternatives:' in document.toPlainText()
    assert 'Actions:' in document.toPlainText()


def test_word_change_and_replacement_clear_held_selection(bar):
    bar.setAltHeld(True)
    bar.setSelector(Qt.Key_3, 3, True)
    assert 'Routes for hint 3' in text(bar)
    bar.update_('unknown single did did had', len('unknown '))
    assert not bar._alt_held
    assert 'Routes for hint' not in text(bar)
    bar.setAltHeld(True)
    bar.setChords({'did': 'd+i'}, None)
    assert not bar._alt_held
    assert '▾' not in text(bar)


def test_keyboard_three_four_focus_and_control_conflict(make_controller, qtbot):
    controller = make_controller(config={'learn_chord_modifiers': True,
                                         'load_chords_on_startup': False})
    controller.loadBook(0)
    view = controller.view()
    view.setAdaptiveChordLessons(False)
    view.setChords({'did': 'd+i', 'do': 'd+o'})
    bar = view.chord_hint_bar
    bar.update_('did did did did', 0)
    console = controller.console
    edit = console.edit
    before = console.text()
    qtbot.keyPress(edit, Qt.Key_Alt)
    for key, index in ((Qt.Key_3, 3), (Qt.Key_4, 4)):
        QApplication.sendEvent(edit, QKeyEvent(QEvent.KeyPress, key, Qt.AltModifier))
        assert f'Routes for hint {index}' in text(bar)
        QApplication.sendEvent(edit, QKeyEvent(QEvent.KeyRelease, key, Qt.AltModifier))
        assert 'Routes for hint 1' in text(bar)
    QApplication.sendEvent(edit, QEvent(QEvent.FocusOut))
    assert 'Routes for hint' not in text(bar)
    qtbot.keyRelease(edit, Qt.Key_Alt)
    QApplication.sendEvent(edit, QKeyEvent(QEvent.KeyPress, Qt.Key_Alt,
                                            Qt.ControlModifier | Qt.AltModifier))
    assert not bar._alt_held
    assert console.text() == before
