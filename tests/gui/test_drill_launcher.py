"""The approved drill plan starts from learned chords and the configured shelf."""
from datetime import date
import os
import subprocess
import sys

import pytest
from qt import QApplication, QMessageBox, QTimer

from retype.services.chords import Chord
from retype.services.drill_review import score
from retype.services.drill_review_storage import DrillReviewStorage


def test_approved_plan_opens_local_drill_and_restores_book(controller, qtbot):
    book = next(book for book in controller.library.books.values()
                if book.title == 'The Yellow Wallpaper')
    controller.loadBook(book.idn)
    view = controller.view()
    view.setChords({'it': Chord('i+t', (105, 116), output='It')})
    view.chord_progress.set_manual_override('it', True)
    controller.console.setText('draft')
    controller._menu_controller.actions['Menu.dailyDrill']['action'].trigger()
    launcher = controller.drill_launcher
    qtbot.waitUntil(lambda: view.drill_context is not None, timeout=10000)
    try:
        assert view.book.title == 'Daily Drill'
        assert view.drill_context.targets == {'it'}
        assert view.drill_context.session.sentences
        assert 'Daily Drill' in view.drill_context._label.text()
    finally:
        view.drill_context.return_to_book()
        launcher.cancel()
    assert view.book is book
    assert controller.console.text() == 'draft'


def test_missing_word_warning_on_native_windows(controller, qtbot):
    if sys.platform != 'win32' or QApplication.platformName() != 'windows':
        pytest.skip('Requires the native Windows Qt platform')
    view = next(value for key, value in controller.views.items()
                if key.name == 'book_view')
    view.setChords({'zyzzyva': Chord('z+y', (122, 121), output='zyzzyva')})
    view.chord_progress.set_manual_override('zyzzyva', True)
    seen = []
    timer = QTimer()
    def dismiss_warning():
        dialog = QApplication.activeModalWidget()
        if isinstance(dialog, QMessageBox):
            seen.append((dialog.windowTitle(), dialog.text(), dialog.detailedText()))
            dialog.accept()
    timer.timeout.connect(dismiss_warning)
    timer.start(50)
    try:
        controller.startDailyDrill()
        qtbot.waitUntil(lambda: bool(seen), timeout=15000)
    finally:
        timer.stop()
        controller.drill_launcher.cancel()
    assert seen == [('Unavailable drill words', '1 due words have no local sentence.', 'zyzzyva')]
    assert view.drill_context is None


def test_approved_plan_starts_and_resumes_from_shelf(controller, qtbot):
    shelf = controller.view()
    view = next(value for key, value in controller.views.items()
                if key.name == 'book_view')
    view.setChords({'it': Chord('i+t', (105, 116), output='It')})
    view.chord_progress.set_manual_override('it', True)
    for _ in range(2):
        controller.startDailyDrill()
        qtbot.waitUntil(lambda: view.drill_context is not None, timeout=10000)
        qtbot.waitUntil(lambda: not controller.drill_launcher._jobs, timeout=10000)
        assert controller.view() is view
        view.drill_context.return_to_book()
        assert controller.view() is shelf
        assert view.book is None
        assert view.display.document().toPlainText() == ''
        assert view.chapter_pos is None and view.cursor_pos is None
        assert controller.drill_launcher.session_view is None
        controller.setView(view)
        assert view.book is None and view.display.document().toPlainText() == ''
        modeline = view.modeline
        assert modeline.title.text() == 'No book loaded'
        assert modeline.t_group.toolTip() == ''
        for label in (modeline.line_pos, modeline.cursor_pos, modeline.chap_pos,
                      modeline.viewed_chap_pos, modeline.chap_total,
                      modeline.chap_total_dupe, modeline.progress):
            assert label.text() == '0'
        controller.setView(shelf)


def test_approved_plan_defers_window_close_until_scan_stops(controller, qtbot):
    if not os.environ.get('RETYPE_CLOSE_TEST_CHILD'):
        env = dict(os.environ, RETYPE_CLOSE_TEST_CHILD='1')
        result = subprocess.run([sys.executable, '-m', 'pytest', '-q',
                                 __file__ + '::test_approved_plan_defers_window_close_until_scan_stops'],
                                env=env, capture_output=True, text=True, timeout=30)
        assert result.returncode == 0, result.stdout + result.stderr
        return
    view = next(value for key, value in controller.views.items()
                if key.name == 'book_view')
    view.setChords({'it': Chord('i+t', (105, 116), output='It')})
    view.chord_progress.set_manual_override('it', True)
    controller.startDailyDrill()
    launcher = controller.drill_launcher
    assert launcher._jobs
    assert not controller._window.close()
    assert controller._window.isVisible()
    qtbot.waitUntil(lambda: not launcher._jobs, timeout=10000)
    qtbot.waitUntil(lambda: not controller._window.isVisible(), timeout=10000)


def test_approved_plan_explains_unavailable_drill_states(controller):
    book = next(book for book in controller.library.books.values()
                if book.title == 'The Yellow Wallpaper')
    controller.loadBook(book.idn)
    view = controller.view()
    view.setChords({})
    controller.startDailyDrill()
    assert 'needs loaded direct-output chords' in controller._window.baseStatus()
    view.setChords({'it': Chord('i+t', (105, 116), output='It')})
    controller.startDailyDrill()
    assert 'no learned loaded chords' in controller._window.baseStatus()
    view.chord_progress.set_manual_override('it', True)
    storage = DrillReviewStorage(controller.library.user_dir)
    state = storage.load()
    assert score(state, 'it', date.today(), 'hinted')
    assert storage.save(state)
    controller.startDailyDrill()
    assert 'No learned chords are due' in controller._window.baseStatus()
