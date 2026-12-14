"""The approved drill plan starts from learned chords and the configured shelf."""
from datetime import date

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
        assert controller.drill_launcher.session_view is None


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
