"""The approved Daily Drill plan checkpoints and scores only once per day."""
from datetime import date
from pathlib import Path

import pytest

from retype.controllers.library import LibraryController
from retype.services.drill_corpus import build_candidates
from retype.services.drill_review_storage import DrillReviewStorage
from retype.services.drill_session import DrillSession


LIBRARY = Path(__file__).resolve().parents[2] / 'library'


def test_approved_plan_resume_keeps_sentence_time_and_review(qapp, tmp_path):
    library = LibraryController(str(tmp_path), [str(LIBRARY)])
    library.instantiateBooks()
    book = next(book for book in library.books.values()
                if book.title == 'The Yellow Wallpaper')
    chapters = [(book.checksum, book.title, index, chapter['plain'], book.author, chapter['html'])
                for index, chapter in enumerate(book.chapters)]
    sentences = [sentence for sentence in build_candidates(chapters, {'the': 'the'})
                 if 'the' in sentence.words][:2]
    storage = DrillReviewStorage(str(tmp_path))
    state = storage.load()
    day = date(2026, 1, 10)
    clock = [0.0]
    session = DrillSession(storage, state, day, sentences, {'the'}, lambda: clock[0])
    assert session.offer('the')
    assert session.grade('the', 'hinted')
    assert not session.grade('the', 'hinted')
    assert session.timer.input()
    clock[0] = 15
    assert session.complete_sentence(len(sentences[0].text))
    restored_storage = DrillReviewStorage(str(tmp_path))
    restored = DrillSession(restored_storage, restored_storage.load(), day,
                            (), set(), lambda: clock[0])
    assert restored.position == 1
    assert restored.sentences == tuple(sentences)
    assert restored.timer.elapsed == 15
    assert restored.state.reviews['the'].due.isoformat() == '2026-01-11'
    assert restored.summary() == {'clean': 0, 'hinted': 1, 'miss': 0,
                                  'unscored': 0, 'remaining_due': 0,
                                  'completed_sentences': 1}
    assert not restored.grade('the', 'hinted')
    assert restored.finish()
    assert not restored.finish()
    assert restored.state.paces == []
    tomorrow = DrillSession(restored_storage, restored.state, date(2026, 1, 11),
                            sentences, {'the'}, lambda: clock[0])
    assert sentences[0].text in tomorrow.history
    assert tomorrow.position == 0
    tomorrow.state.day_plan['version'] = 999
    assert restored_storage.save(tomorrow.state)
    before = (tmp_path / 'daily-drill.json').read_bytes()
    reopened = DrillReviewStorage(str(tmp_path))
    future = reopened.load()
    with pytest.raises(ValueError, match='unsupported drill checkpoint'):
        DrillSession(reopened, future, date(2026, 1, 11), sentences,
                     {'the'}, lambda: clock[0])
    assert (tmp_path / 'daily-drill.json').read_bytes() == before
