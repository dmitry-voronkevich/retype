"""The approved plan indexes the local shelf without blocking on ranking."""
from datetime import date
from pathlib import Path
from shutil import copyfile
from zipfile import ZipFile

from retype.controllers.library import LibraryController
from retype.services.drill_indexer import DrillIndexer
from retype.services.drill_review import DrillState


LIBRARY = Path(__file__).resolve().parents[2] / 'library'


def test_approved_plan_indexes_and_reuses_checksum_cache(qtbot, tmp_path):
    library = LibraryController(str(tmp_path), [str(LIBRARY)])
    library.instantiateBooks()
    book = next(book for book in library.books.values()
                if book.title == 'The Yellow Wallpaper')
    cache = {}
    indexer = DrillIndexer([book], {'wallpaper': 'wallpaper'}, DrillState(),
                           {'wallpaper', 'unfindable'}, date(2026, 1, 10), cache)
    with qtbot.waitSignal(indexer.ready, timeout=10000) as signal:
        indexer.start()
    initial, reserve, missing, frequencies = signal.args[0]
    qtbot.waitUntil(lambda: indexer._finished, timeout=10000)
    assert initial and initial[0].checksum == book.checksum
    assert 'wallpaper' in initial[0].words
    assert missing == {'unfindable'}
    assert frequencies['wallpaper'] > 0
    assert cache
    second = DrillIndexer([book], {'wallpaper': 'wallpaper'}, DrillState(),
                          {'wallpaper'}, date(2026, 1, 10), cache)
    with qtbot.waitSignal(second.ready, timeout=10000) as again:
        second.start()
    qtbot.waitUntil(lambda: second._finished, timeout=10000)
    assert again.args[0][0] == initial
    assert not second.records


def test_approved_plan_indexes_other_books_after_a_broken_chapter(qtbot, tmp_path):
    library = LibraryController(str(tmp_path), [str(LIBRARY)])
    library.instantiateBooks()
    bad = next(book for book in library.books.values() if book.title == 'The Time Machine')
    good = next(book for book in library.books.values() if book.title == 'The Yellow Wallpaper')
    bad._getItems(bad._book)
    chapter = next(item for item in bad._unparsed_chapters if 'nav' not in item.properties)
    chapter.set_content(b'')
    indexer = DrillIndexer([bad, good], {'wallpaper': 'wallpaper'}, DrillState(),
                           {'wallpaper'}, date(2026, 1, 10))
    with qtbot.waitSignal(indexer.ready, timeout=10000) as result:
        indexer.start()
    qtbot.waitUntil(lambda: indexer._finished, timeout=10000)
    assert indexer.errors
    assert result.args[0][0][0].checksum == good.checksum


def test_approved_plan_invalidates_cache_for_changed_epub(qtbot, tmp_path):
    shelf = tmp_path / 'shelf'
    shelf.mkdir()
    path = shelf / 'The_Yellow_Wallpaper.epub'
    copyfile(LIBRARY / path.name, path)
    cache = {}

    def open_book():
        library = LibraryController(str(tmp_path), [str(shelf)])
        library.instantiateBooks()
        return next(iter(library.books.values()))

    original = open_book()
    first = DrillIndexer([original], {'wallpaper': 'wallpaper'}, DrillState(),
                         {'wallpaper'}, date(2026, 1, 10), cache)
    with qtbot.waitSignal(first.ready, timeout=10000):
        first.start()
    qtbot.waitUntil(lambda: first._finished, timeout=10000)
    with ZipFile(path, 'a') as epub:
        epub.comment = b'local copy'
    changed = open_book()
    assert changed.checksum != original.checksum
    second = DrillIndexer([changed], {'wallpaper': 'wallpaper'}, DrillState(),
                          {'wallpaper'}, date(2026, 1, 10), cache)
    with qtbot.waitSignal(second.ready, timeout=10000) as result:
        second.start()
    qtbot.waitUntil(lambda: second._finished, timeout=10000)
    assert result.args[0][0][0].checksum == changed.checksum
    assert changed.checksum in second.records
