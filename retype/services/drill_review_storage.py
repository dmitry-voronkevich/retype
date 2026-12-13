"""Versioned local persistence for daily drill review state."""
import json
import math
import os
import tempfile
from datetime import date

from retype.services.drill_review import (DrillState, Review, INTERVALS,
                                         OUTCOME_LIMIT, PAIR_LIMIT, PACE_LIMIT)


FILENAME = 'daily-drill.json'
VERSION = 1


def _day(value):
    return date.fromisoformat(value) if value is not None else None


def _read(data):
    if not isinstance(data, dict) or data.get('version') != VERSION:
        raise ValueError('unsupported drill state version')
    if set(data) != {'version', 'reviews', 'pairs', 'paces', 'day_plan'}:
        raise ValueError('unsupported drill state fields')
    if not isinstance(data['reviews'], dict) or not isinstance(data['pairs'], list):
        raise ValueError('invalid review data')
    state = DrillState()
    for word, item in data['reviews'].items():
        if not isinstance(word, str) or not word or not isinstance(item, dict) or \
           set(item) != {'rung', 'due', 'last_scored', 'last_offer', 'outcomes'}:
            raise ValueError('invalid review')
        rung, outcomes = item['rung'], item['outcomes']
        if type(rung) is not int or not 0 <= rung < len(INTERVALS) or \
           not isinstance(outcomes, list) or len(outcomes) > OUTCOME_LIMIT or \
           any(outcome not in ('clean', 'hinted', 'miss') for outcome in outcomes):
            raise ValueError('invalid review history')
        state.reviews[word] = Review(rung, _day(item['due']),
                                     _day(item['last_scored']),
                                     _day(item['last_offer']), outcomes)
    if len(data['pairs']) > PAIR_LIMIT:
        raise ValueError('too many substitution pairs')
    for item in data['pairs']:
        if not isinstance(item, list) or len(item) != 3:
            raise ValueError('invalid substitution')
        expected, observed, count = item
        if not isinstance(expected, str) or not expected or \
           not isinstance(observed, str) or not observed or expected == observed or \
           type(count) is not int or count < 1 or (expected, observed) in state.pairs:
            raise ValueError('invalid substitution')
        state.pairs[(expected, observed)] = count
    paces = data['paces']
    if not isinstance(paces, list) or len(paces) > PACE_LIMIT or any(
            type(pace) not in (int, float) or not math.isfinite(pace) or pace <= 0
            for pace in paces):
        raise ValueError('invalid pace')
    if data['day_plan'] is not None and not isinstance(data['day_plan'], dict):
        raise ValueError('invalid day plan')
    state.paces = paces
    state.day_plan = data['day_plan']
    return state


def _data(state):
    def iso(value):
        return value.isoformat() if value is not None else None
    return {'version': VERSION,
            'reviews': {word: {'rung': item.rung, 'due': iso(item.due),
                               'last_scored': iso(item.last_scored),
                               'last_offer': iso(item.last_offer),
                               'outcomes': item.outcomes}
                        for word, item in state.reviews.items()},
            'pairs': [[*pair, count] for pair, count in sorted(state.pairs.items())],
            'paces': state.paces, 'day_plan': state.day_plan}


class DrillReviewStorage:
    """Preserve unreadable or future files instead of replacing their data."""

    def __init__(self, user_dir):
        self.path = os.path.join(user_dir, FILENAME)
        self.writable = True
        self.error = None
        self._loaded = False

    def load(self):
        self._loaded = True
        try:
            with open(self.path, encoding='utf-8') as source:
                return _read(json.load(source))
        except FileNotFoundError:
            return DrillState()
        except (OSError, ValueError, TypeError, KeyError, OverflowError) as error:
            self.writable = False
            self.error = str(error)
            return DrillState()

    def save(self, state):
        if not self._loaded:
            self.load()
        if not self.writable:
            return False
        temporary = None
        try:
            data = _data(state)
            _read(data)
            payload = json.dumps(data, ensure_ascii=False, allow_nan=False,
                                 indent=2, sort_keys=True)
            with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8',
                                             dir=os.path.dirname(self.path),
                                             prefix='.daily-drill-',
                                             delete=False) as target:
                temporary = target.name
                target.write(payload)
                target.flush()
                os.fsync(target.fileno())
            os.replace(temporary, self.path)
            return True
        except (OSError, ValueError, TypeError, KeyError, OverflowError) as error:
            self.error = str(error)
            return False
        finally:
            if temporary and os.path.exists(temporary):
                os.unlink(temporary)
