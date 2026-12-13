"""Daily drill review policy, independent of the typing and book views.

Callers supply normalized direct-output keys, a local calendar date and observed
outcomes. This service does not infer a chord attempt from editor input.
"""
from dataclasses import dataclass, field
from datetime import date, timedelta
from fractions import Fraction


INTERVALS = (1, 3, 7, 14, 30)
OUTCOME_LIMIT = 8
PAIR_LIMIT = 128
PACE_LIMIT = 5


@dataclass
class Review:
    rung: int = 0
    due: date | None = None
    last_scored: date | None = None
    last_offer: date | None = None
    outcomes: list[str] = field(default_factory=list)


@dataclass
class DrillState:
    reviews: dict[str, Review] = field(default_factory=dict)
    pairs: dict[tuple[str, str], int] = field(default_factory=dict)
    paces: list[float] = field(default_factory=list)
    day_plan: dict | None = None


def learned_words(direct_words, mastery):
    """Join the loaded direct-word keys to effective cumulative mastery."""
    return {key for key in direct_words
            if key in mastery and mastery[key].is_mastered}


def score(state, word, day, outcome, observed=None):
    """Score the first known outcome on a local day; unknowns consume nothing.

    A probable miss must already have passed the editor's conservative direct
    output and provenance checks. This layer stores no raw input events.
    """
    if outcome not in ('clean', 'hinted', 'miss', 'unknown'):
        raise ValueError('unsupported drill outcome')
    if outcome == 'unknown':
        return False
    if outcome == 'miss' and (not observed or observed == word):
        raise ValueError('a probable miss requires a different observed word')
    review = state.reviews.setdefault(word, Review())
    if review.last_scored is not None and day <= review.last_scored:
        return False
    if outcome == 'clean':
        interval = INTERVALS[review.rung]
        review.rung = min(review.rung + 1, len(INTERVALS) - 1)
    elif outcome == 'hinted':
        interval = min(INTERVALS[max(0, review.rung - 1)], 7)
    else:
        interval = 1
        review.rung = 0
        pair = (word, observed)
        if pair in state.pairs or len(state.pairs) < PAIR_LIMIT:
            state.pairs[pair] = state.pairs.get(pair, 0) + 1
    review.due = day + timedelta(days=interval)
    review.last_scored = day
    review.outcomes = (review.outcomes + [outcome])[-OUTCOME_LIMIT:]
    return True


def offered(state, word, day):
    """Record actual cursor arrival, never a generated plan's selection."""
    review = state.reviews.setdefault(word, Review())
    if review.last_offer is None or day > review.last_offer:
        review.last_offer = day


def select_due(state, eligible, representable, frequencies, day):
    """Return deterministic priority order with reserved coverage positions.

    Frequencies are nonnegative corpus occurrence counts; powers-of-two bands
    keep exceptionally common words from dominating a tie indefinitely.
    """
    words = [word for word in set(eligible) & set(representable)
             if state.reviews.get(word, Review()).due is None or
             state.reviews[word].due <= day]

    def priority(word):
        review = state.reviews.get(word, Review())
        misses = review.outcomes.count('miss')
        rate = Fraction(misses, len(review.outcomes)) if review.outcomes else 0
        frequency = max(0, frequencies.get(word, 0))
        return (review.due or date.min, -rate, -frequency.bit_length(), word)

    def waiting(word):
        review = state.reviews.get(word, Review())
        return (review.last_offer or date.min, priority(word))

    ordered = []
    while words:
        position = len(ordered) + 1
        chosen = min(words, key=waiting if position == 1 or position % 4 == 0
                     else priority)
        words.remove(chosen)
        ordered.append(chosen)
    return ordered


def add_pace(state, accepted_characters, active_seconds):
    """Keep usable drill rates only; the consumer calculates the median."""
    if accepted_characters <= 0 or active_seconds < 60:
        return False
    state.paces = (state.paces + [accepted_characters * 60 / active_seconds])[-PACE_LIMIT:]
    return True
