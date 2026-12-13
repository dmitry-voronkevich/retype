"""The approved drill plan detects local shelf changes by EPUB checksum."""
from pathlib import Path
from shutil import copyfile
from zipfile import ZipFile

from retype.services.drill_shelf import DrillShelfScan


LIBRARY = Path(__file__).resolve().parents[2] / 'library'


def test_approved_plan_fingerprints_changed_and_added_local_books(qtbot, tmp_path):
    first = tmp_path / 'The_Yellow_Wallpaper.epub'
    second = tmp_path / 'The_Time_Machine.epub'
    copyfile(LIBRARY / first.name, first)

    def scan():
        worker = DrillShelfScan([str(tmp_path)])
        with qtbot.waitSignal(worker.result, timeout=10000) as result:
            worker.start()
        worker.cancel()
        return dict(result.args[0])

    before = scan()
    copyfile(LIBRARY / second.name, second)
    with ZipFile(first, 'a') as epub:
        epub.comment = b'local copy'
    after = scan()
    assert set(after) == {str(first), str(second)}
    assert before[str(first)] != after[str(first)]
