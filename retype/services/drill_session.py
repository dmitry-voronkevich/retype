"""A local, checkpointed Daily Drill session independent of the UI."""
from dataclasses import asdict
from math import isfinite

from retype.services.drill_corpus import Sentence
from retype.services.drill_review import add_pace, offered, score
from retype.services.drill_timer import DrillTimer, LIMIT_SECONDS


def _encode(sentence):
    data = asdict(sentence)
    data['words'] = sorted(sentence.words)
    data['occurrences'] = list(sentence.occurrences)
    return data


def _decode(data):
    return Sentence(data['checksum'], data['title'], data['chapter'],
                    data['start'], data['end'], data['text'],
                    frozenset(data['words']), tuple(data['occurrences']),
                    data.get('author', ''))


def validate_plan(plan):
    if plan is None:
        return
    fields = {'version', 'day', 'sentences', 'targets', 'position', 'accepted',
              'elapsed', 'finished', 'history', 'missing', 'frequencies'}
    if not isinstance(plan, dict) or type(plan.get('version')) is not int or \
       not ((plan['version'] == 1 and set(plan) == fields) or
            (plan['version'] == 2 and set(plan) == fields | {'incomplete'} and
             type(plan['incomplete']) is bool)):
        raise ValueError('unsupported drill checkpoint')
    from datetime import date
    if not isinstance(plan['day'], str):
        raise ValueError('invalid drill checkpoint day')
    date.fromisoformat(plan['day'])
    sentences = plan['sentences']
    if not isinstance(sentences, list) or not sentences:
        raise ValueError('invalid drill sentences')
    for item in sentences:
        if not isinstance(item, dict) or set(item) != {
                'checksum', 'title', 'chapter', 'start', 'end', 'text',
                'words', 'occurrences', 'author'}:
            raise ValueError('invalid drill sentence')
        if any(not isinstance(item[key], str) for key in
               ('checksum', 'title', 'text', 'author')) or not item['text']:
            raise ValueError('invalid drill sentence text')
        if any(type(item[key]) is not int or item[key] < 0 for key in
               ('chapter', 'start', 'end')) or \
           item['end'] - item['start'] != len(item['text']):
            raise ValueError('invalid drill source span')
        for key in ('words', 'occurrences'):
            if not isinstance(item[key], list) or any(
                    not isinstance(word, str) or not word for word in item[key]):
                raise ValueError('invalid drill sentence words')
        if set(item['words']) != set(item['occurrences']):
            raise ValueError('inconsistent drill sentence words')
    for key in ('targets', 'history', 'missing'):
        if not isinstance(plan[key], list) or any(
                not isinstance(word, str) or not word for word in plan[key]):
            raise ValueError('invalid drill checkpoint list')
    if type(plan['position']) is not int or not 0 <= plan['position'] <= len(sentences) or \
       type(plan['accepted']) is not int or plan['accepted'] < 0 or \
       type(plan['finished']) is not bool or \
       type(plan['elapsed']) not in (int, float) or not isfinite(plan['elapsed']) or \
       not 0 <= plan['elapsed'] <= LIMIT_SECONDS:
        raise ValueError('invalid drill checkpoint progress')
    frequencies = plan['frequencies']
    if not isinstance(frequencies, dict) or any(
            not isinstance(word, str) or not word or type(count) is not int or count < 0
            for word, count in frequencies.items()):
        raise ValueError('invalid drill frequencies')


def recent_contexts(plan):
    if not isinstance(plan, dict):
        return []
    history = [text for text in plan.get('history', []) if isinstance(text, str)]
    sentences = plan.get('sentences', [])
    position = plan.get('position', 0)
    if isinstance(sentences, list) and type(position) is int and position >= 0:
        history.extend(item['text'] for item in sentences[:position + 1]
                       if isinstance(item, dict) and isinstance(item.get('text'), str))
    return list(dict.fromkeys(history))[-256:]


class DrillSession:
    def __init__(self, storage, state, day, sentences, targets, clock, missing=(),
                 frequencies=None, incomplete=False):
        self.storage = storage
        self.state = state
        self.day = day
        previous = state.day_plan
        validate_plan(previous)
        self.history = list(previous.get('history', [])) if previous and \
            previous.get('day') == day.isoformat() else recent_contexts(previous)
        if previous and previous.get('day') == day.isoformat():
            self.sentences = tuple(_decode(item) for item in previous['sentences'])
            self.targets = frozenset(previous['targets'])
            self.missing = tuple(previous.get('missing', ()))
            self.incomplete = previous.get('incomplete', False)
            self.frequencies = dict(previous.get('frequencies', {}))
            self.position = previous['position']
            self.accepted = previous['accepted']
            self.finished = previous['finished']
            self.timer = DrillTimer(previous['elapsed'], clock)
        else:
            self.sentences = tuple(sentences)
            self.targets = frozenset(targets)
            self.missing = tuple(sorted(missing))
            self.incomplete = bool(incomplete)
            self.frequencies = {word: frequencies.get(word, 0)
                                for word in self.targets} if frequencies else {}
            self.position = 0
            self.accepted = 0
            self.finished = False
            self.timer = DrillTimer(clock=clock)
            self.checkpoint()

    def checkpoint(self):
        elapsed = self.timer.tick()
        self.state.day_plan = {
            'version': 2,
            'incomplete': self.incomplete,
            'day': self.day.isoformat(),
            'sentences': [_encode(sentence) for sentence in self.sentences],
            'targets': sorted(self.targets),
            'position': self.position,
            'accepted': self.accepted,
            'elapsed': elapsed,
            'finished': self.finished,
            'history': self.history,
            'missing': list(self.missing),
            'frequencies': self.frequencies,
        }
        return self.storage.save(self.state)

    def _current_target(self, word):
        return not self.finished and self.timer.tick() < LIMIT_SECONDS and \
            self.position < len(self.sentences) and word in self.targets and \
            word in self.sentences[self.position].words

    def offer(self, word):
        if not self._current_target(word):
            return False
        offered(self.state, word, self.day)
        return self.checkpoint()

    def grade(self, word, outcome, observed=None):
        if not self._current_target(word) or \
           word not in self.state.reviews or \
           self.state.reviews[word].last_offer != self.day:
            return False
        if not score(self.state, word, self.day, outcome, observed):
            return False
        return self.checkpoint()

    def complete_sentence(self, accepted_characters):
        if self.finished or self.timer.tick() >= LIMIT_SECONDS or \
           self.position >= len(self.sentences):
            return False
        self.position += 1
        self.accepted += max(0, int(accepted_characters))
        return self.checkpoint()

    def summary(self):
        counts = {'clean': 0, 'hinted': 0, 'miss': 0, 'unscored': 0,
                  'remaining_due': 0, 'completed_sentences': self.position}
        for word in self.targets:
            review = self.state.reviews.get(word)
            if review and review.last_scored == self.day and review.outcomes:
                counts[review.outcomes[-1]] += 1
            elif review and review.last_offer == self.day:
                counts['unscored'] += 1
            if review is None or review.due is None or review.due <= self.day:
                counts['remaining_due'] += 1
        return counts

    def finish(self):
        if self.finished:
            return False
        self.timer.pause()
        self.finished = True
        add_pace(self.state, self.accepted, self.timer.elapsed)
        return self.checkpoint()
