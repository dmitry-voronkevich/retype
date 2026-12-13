"""The approved daily-drill plan specifies review dates and local isolation."""
from datetime import date, timedelta

from qt import QLockFile

from retype.services.chord_lessons import ChordMasteryProgress, ChordMasteryStorage
from retype.services.drill_review import (DrillState, Review, add_pace,
                                          learned_words, offered, score,
                                          select_due)
from retype.services.drill_review_storage import DrillReviewStorage


def test_approved_plan_joins_loaded_words_to_effective_mastery(tmp_path):
    storage = ChordMasteryStorage(str(tmp_path))
    assert storage.save({'the': 10, 'and': 10},
                        {'and': False, 'time': True, 'wallpaper': True})
    mastery = ChordMasteryProgress(ChordMasteryStorage(str(tmp_path)))
    loaded = {'the': ['t', 'h'], 'and': ['a', 'n'], 'time': ['t', 'm']}
    assert learned_words(loaded, mastery.all_progress()) == {'the', 'time'}


def test_approved_plan_ladder_hints_misses_and_one_grade_per_day():
    state = DrillState()
    day = date(2026, 1, 1)
    for interval in (1, 3, 7, 14, 30, 30):
        assert score(state, 'the', day, 'clean')
        assert state.reviews['the'].due == day + timedelta(days=interval)
        assert not score(state, 'the', day, 'miss', 'and')
        day += timedelta(days=interval + 1)
    assert score(state, 'the', day, 'hinted')
    assert state.reviews['the'].due == day + timedelta(days=7)
    day += timedelta(days=7)
    assert score(state, 'the', day, 'miss', 'and')
    assert state.reviews['the'].due == day + timedelta(days=1)
    assert state.pairs == {('the', 'and'): 1}
    day += timedelta(days=1)
    assert not score(state, 'the', day, 'unknown')
    assert state.reviews['the'].due == day
    assert score(state, 'the', day, 'clean')
    assert state.reviews['the'].due == day + timedelta(days=1)
    assert len(state.reviews['the'].outcomes) == 8
    fresh = DrillState()
    assert score(fresh, 'and', day, 'hinted')
    assert fresh.reviews['and'].due == day + timedelta(days=1)
    day += timedelta(days=1)
    assert score(fresh, 'and', day, 'clean')
    day += timedelta(days=1)
    assert score(fresh, 'and', day, 'clean')
    day += timedelta(days=3)
    assert score(fresh, 'and', day, 'hinted')
    assert fresh.reviews['and'].due == day + timedelta(days=3)
    day += timedelta(days=3)
    assert score(fresh, 'and', day, 'clean')
    assert fresh.reviews['and'].due == day + timedelta(days=7)


def test_approved_plan_reserves_long_waiting_representable_words():
    day = date(2026, 2, 1)
    state = DrillState(reviews={
        'the': Review(due=day, last_offer=day - timedelta(days=1)),
        'and': Review(due=day, last_offer=day - timedelta(days=2), outcomes=['miss']),
        'time': Review(due=day, last_offer=day - timedelta(days=3)),
        'wallpaper': Review(due=day, last_offer=day - timedelta(days=10)),
        'yellow': Review(due=day, last_offer=day - timedelta(days=4)),
        'house': Review(due=day + timedelta(days=1)),
    })
    words = {'the', 'and', 'time', 'wallpaper', 'yellow', 'house', 'work'}
    order = select_due(state, words, words - {'work'},
                       {'the': 1000, 'and': 200, 'time': 20, 'wallpaper': 1}, day)
    assert order == ['wallpaper', 'and', 'the', 'yellow', 'time']
    offered(state, 'wallpaper', day)
    assert select_due(state, words, words - {'work'}, {}, day)[0] == 'yellow'
    state.reviews['time'].due = day - timedelta(days=1)
    offered(state, 'work', day)
    assert select_due(state, words, words, {'work': 1000}, day)[1] == 'time'
    tied = DrillState(reviews={
        'and': Review(due=day, last_offer=day,
                      outcomes=['miss', 'miss', 'clean', 'clean', 'clean', 'clean']),
        'the': Review(due=day, last_offer=day, outcomes=['miss']),
        'time': Review(due=day, last_offer=day),
        'yellow': Review(due=day, last_offer=day),
        'wallpaper': Review(due=day, last_offer=day - timedelta(days=1)),
    })
    assert select_due(tied, tied.reviews, tied.reviews,
                      {'yellow': 100, 'time': 1}, day) == [
                          'wallpaper', 'the', 'and', 'yellow', 'time']
    del tied.reviews['the']
    del tied.reviews['and']
    assert select_due(tied, tied.reviews, tied.reviews,
                      {'yellow': 100, 'time': 1}, day) == [
                          'wallpaper', 'yellow', 'time']


def test_approved_plan_atomic_store_preserves_review_and_incompatible_files(tmp_path, monkeypatch):
    day = date(2026, 3, 1)
    state = DrillState()
    score(state, 'the', day, 'miss', 'and')
    offered(state, 'the', day)
    assert add_pace(state, 180, 60)
    assert not add_pace(state, 20, 30)
    state.day_plan = {'day': day.isoformat(), 'sentence': 2, 'active_seconds': 62}
    storage = DrillReviewStorage(str(tmp_path))
    assert storage.save(state)
    competing = DrillReviewStorage(str(tmp_path))
    competing_state = competing.load()
    state.day_plan['sentence'] = 3
    assert storage.save(state)
    assert not competing.save(competing_state)
    assert 'changed on disk' in competing.error
    assert DrillReviewStorage(str(tmp_path)).load() == state
    path = tmp_path / 'daily-drill.json'
    original = path.read_bytes()
    lock = QLockFile(str(path) + '.lock')
    assert lock.tryLock(0)
    try:
        assert not storage.save(state)
        assert 'locked' in storage.error
        assert path.read_bytes() == original
    finally:
        lock.unlock()
    with monkeypatch.context() as patch:
        def fail_replace(*args):
            raise OSError('replacement failed')
        patch.setattr('retype.services.drill_review_storage.os.replace', fail_replace)
        assert not storage.save(state)
        assert 'replacement failed' in storage.error
    assert path.read_bytes() == original
    assert sorted(item.name for item in tmp_path.iterdir()) == ['daily-drill.json']
    external = b'{"version": 99}'
    path.write_bytes(external)
    assert not storage.save(state)
    assert path.read_bytes() == external
    assert 'changed on disk' in storage.error
    for contents in ('{"version": 99}', '{not json',
                     '{"version":true,"reviews":{},"pairs":[],"paces":[],'
                     '"day_plan":null}',
                     '{"version":1.0,"reviews":{},"pairs":[],"paces":[],'
                     '"day_plan":null}',
                     '{"version":1,"reviews":{},"pairs":[],"paces":[],'
                     '"day_plan":{"value":NaN}}', '[' * 2000 + ']' * 2000):
        path.write_text(contents)
        blocked = DrillReviewStorage(str(tmp_path))
        assert not blocked.save(state)
        assert blocked.error
        assert path.read_text() == contents
    assert not (tmp_path / 'chord-mastery.json').exists()
    path.unlink()
    missing = DrillReviewStorage(str(tmp_path))
    missing.load()
    path.write_bytes(external)
    assert not missing.save(state)
    assert path.read_bytes() == external
    path.unlink()
    cleanup = DrillReviewStorage(str(tmp_path))
    with monkeypatch.context() as patch:
        patch.setattr('retype.services.drill_review_storage.os.replace', fail_replace)
        patch.setattr('retype.services.drill_review_storage.os.unlink', fail_replace)
        assert not cleanup.save(state)
        assert 'replacement failed' in cleanup.error
        assert 'cleanup failed' in cleanup.error
