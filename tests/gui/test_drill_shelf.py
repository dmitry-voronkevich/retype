"""The approved drill plan detects local shelf changes by EPUB checksum."""
import hashlib
from pathlib import Path
from shutil import copyfile
from zipfile import ZipFile

from retype.services.drill_shelf import DrillShelfScan
from retype.services import drill_shelf


LIBRARY = Path(__file__).resolve().parents[2] / 'library'


def test_approved_plan_fingerprints_changed_and_added_local_books(qtbot, tmp_path):
    first = tmp_path / 'The_Yellow_Wallpaper.epub'
    second = tmp_path / 'The_Time_Machine.epub'
    copyfile(LIBRARY / first.name, first)

    def scan():
        worker = DrillShelfScan([str(tmp_path / 'unavailable'), str(tmp_path)])
        with qtbot.waitSignal(worker.result, timeout=10000) as result:
            worker.start()
        qtbot.waitUntil(lambda: not worker.isRunning(), timeout=10000)
        assert worker.errors == ['Configured library folder is unavailable']
        return dict(result.args[0])

    before = scan()
    copyfile(LIBRARY / second.name, second)
    with ZipFile(first, 'a') as epub:
        epub.comment = b'local copy'
    after = scan()
    assert set(after) == {str(first), str(second)}
    assert before[str(first)] != after[str(first)]


def test_approved_plan_parses_the_same_bytes_it_fingerprinted(qtbot, tmp_path, monkeypatch):
    path = tmp_path / 'book.epub'
    copyfile(LIBRARY / 'The_Yellow_Wallpaper.epub', path)
    expected = hashlib.md5(path.read_bytes()).hexdigest()
    read_epub = drill_shelf.epub.read_epub

    def replace_source(snapshot, **options):
        copyfile(LIBRARY / 'The_Time_Machine.epub', path)
        return read_epub(snapshot, **options)

    monkeypatch.setattr(drill_shelf.epub, 'read_epub', replace_source)
    worker = DrillShelfScan([str(tmp_path)], set())
    with qtbot.waitSignal(worker.result, timeout=10000) as result:
        worker.start()
    qtbot.waitUntil(lambda: not worker.isRunning(), timeout=10000)
    assert dict(result.args[0])[str(path)] == expected
    assert worker.books[expected].title == 'The Yellow Wallpaper'


def test_approved_plan_keeps_readable_books_when_one_epub_is_truncated(qtbot, tmp_path):
    good = tmp_path / 'The_Yellow_Wallpaper.epub'
    bad = tmp_path / 'The_Time_Machine.epub'
    copyfile(LIBRARY / good.name, good)
    bad.write_bytes((LIBRARY / bad.name).read_bytes()[:64])
    worker = DrillShelfScan([str(tmp_path)], set())
    with qtbot.waitSignal(worker.result, timeout=10000) as result:
        worker.start()
    qtbot.waitUntil(lambda: not worker.isRunning(), timeout=10000)
    assert list(dict(result.args[0])) == [str(good)]
    assert worker.errors
    assert len(worker.books) == 1
