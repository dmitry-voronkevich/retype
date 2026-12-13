"""The approved Daily Drill plan uses real attributed local EPUB sentences."""
from datetime import date
from pathlib import Path

from qt import QTextBrowser

from retype.controllers.library import LibraryController
from retype.services.drill_book import DrillBook
from retype.services.drill_corpus import build_candidates, select_sentences
from retype.services.drill_review import DrillState, Review


LIBRARY = Path(__file__).resolve().parents[2] / 'library'


def test_approved_plan_extracts_real_sentences_and_source_spans(qapp, tmp_path):
    library = LibraryController(str(tmp_path), [str(LIBRARY)])
    library.instantiateBooks()
    books = {book.title: book for book in library.books.values()}
    for title, expected in (
        ('The Time Machine', 'The Time Traveller (for so it will be convenient to speak of him) was expounding a recondite matter to us.'),
        ('The Yellow Wallpaper', 'It is very seldom that mere ordinary people like John and myself secure ancestral halls for the summer.'),
    ):
        book = books[title]
        chapters = [(book.checksum, title, number, chapter['plain'], book.author, chapter['html'])
                    for number, chapter in book.drillChapters()]
        candidates = list(build_candidates(chapters, {'the': 'the', 'time': 'time'}))
        candidate = next(item for item in candidates if item.text == expected)
        chapter_text = book.chapters[candidate.chapter]['plain']
        assert chapter_text[candidate.start:candidate.end] == expected
        assert candidate.checksum == book.checksum
        assert candidate.title == title
        assert candidate.author == book.author
        generated = DrillBook([candidate])
        display = QTextBrowser()
        display.setHtml(generated.chapters[0]['html'])
        assert display.toPlainText() == candidate.text
        if title == 'The Time Machine':
            assert any(item.text == '“Has Mr. ——— gone out that way?” said I.'
                       for item in candidates)
            assert all(item.text != 'And the salt.”' for item in candidates)
            assert any('I want something to eat.' in item.text and
                       item.text.endswith('And the salt.”') for item in candidates)


def test_approved_plan_keeps_parenthetical_punctuation_inside_sentence(qapp, tmp_path):
    library = LibraryController(str(tmp_path), [str(LIBRARY)])
    library.instantiateBooks()
    book = next(book for book in library.books.values()
                if 'Jekyll and Mr. Hyde' in book.title)
    chapters = ((book.checksum, book.title, number, chapter['plain'], book.author, chapter['html'])
                for number, chapter in book.drillChapters())
    candidates = list(build_candidates(chapters, {'the': 'the'}))
    expected = ('This, then, is the last time, short of a miracle, that Henry '
                'Jekyll can think his own thoughts or see his own face '
                '(now how sadly altered!) in the glass.')
    assert any(item.text == expected for item in candidates)
    assert all(item.text != 'in the glass.' for item in candidates)


def test_approved_plan_ranks_due_targets_and_reports_missing(qapp, tmp_path):
    library = LibraryController(str(tmp_path), [str(LIBRARY)])
    library.instantiateBooks()
    book = next(book for book in library.books.values()
                if book.title == 'The Yellow Wallpaper')
    chapters = [(book.checksum, book.title, number, chapter['plain'], book.author, chapter['html'])
                for number, chapter in enumerate(book.chapters)]
    candidates = list(build_candidates(chapters, {
        'wallpaper': 'wallpaper', 'John': 'john', 'the': 'the'}))
    day = date(2026, 1, 10)
    state = DrillState(reviews={'wallpaper': Review(last_offer=date(2026, 1, 1)),
                                'john': Review(last_offer=date(2026, 1, 9)),
                                'the': Review(due=date(2026, 1, 11))})
    initial, reserve, missing, frequencies = select_sentences(
        state, {'wallpaper', 'john', 'the', 'unfindable'}, candidates, day)
    assert initial
    assert 'wallpaper' in initial[0].words
    assert missing == {'unfindable'}
    assert frequencies['wallpaper'] > 0
    assert any('john' in item.words for item in initial + reserve)
    assert len({item.text for item in initial + reserve}) == len(initial + reserve)


def test_approved_plan_queues_a_paced_reserve_without_padding(qapp, tmp_path):
    library = LibraryController(str(tmp_path), [str(LIBRARY)])
    library.instantiateBooks()
    book = next(book for book in library.books.values()
                if book.title == 'The Yellow Wallpaper')
    chapters = ((book.checksum, book.title, index, chapter['plain'],
                 book.author, chapter['html']) for index, chapter in book.drillChapters())
    candidates = list(build_candidates(chapters, {'the': 'the'}))
    initial, reserve, missing, _ = select_sentences(
        DrillState(), {'the'}, candidates, date(2026, 1, 10))
    assert not missing
    assert sum(len(item.text) for item in initial) >= 2700
    assert reserve
    assert all('the' in item.words for item in initial + reserve)
    fresh, _, _, _ = select_sentences(DrillState(), {'the'}, candidates,
                                      date(2026, 1, 10),
                                      recent=[initial[0].text])
    assert fresh[0].text != initial[0].text
