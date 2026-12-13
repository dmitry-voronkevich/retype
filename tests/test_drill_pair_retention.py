"""The selected review decision retains recently observed substitution pairs."""
from datetime import date, timedelta

from retype.services import drill_review
from retype.services.drill_review import DrillState, score
from retype.services.drill_review_storage import DrillReviewStorage


def test_recent_substitution_pairs_survive_restart_and_evict_oldest(tmp_path, monkeypatch):
    monkeypatch.setattr(drill_review, 'PAIR_LIMIT', 2)
    state = DrillState()
    day = date(2026, 3, 1)
    assert score(state, 'the', day, 'miss', 'and')
    assert score(state, 'time', day, 'miss', 'house')
    assert score(state, 'the', day + timedelta(days=1), 'miss', 'and')
    store = DrillReviewStorage(str(tmp_path))
    assert store.save(state)
    state = DrillReviewStorage(str(tmp_path)).load()
    assert score(state, 'yellow', day, 'miss', 'wallpaper')
    assert state.pairs == {('the', 'and'): 2, ('yellow', 'wallpaper'): 1}
    assert score(state, 'time', day + timedelta(days=1), 'miss', 'house')
    assert state.pairs == {('yellow', 'wallpaper'): 1, ('time', 'house'): 1}
