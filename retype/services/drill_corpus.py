"""Local sentence candidates for the approved daily chord drill.

Extraction accepts already-rendered chapter text so Qt objects stay on their
owning thread. Source offsets refer to that exact plain text, not EPUB bytes.
"""
from collections import Counter
from dataclasses import dataclass
import re
from statistics import median

from lxml.html import fromstring

from retype.services.chords import WORD_RE
from retype.services.drill_review import select_due


_ABBREVIATIONS = frozenset(('mr', 'mrs', 'ms', 'dr', 'st', 'jr', 'sr',
                            'prof', 'rev', 'etc', 'e.g', 'i.e'))
_END = re.compile(r'[.!?]+[\"\u201d\u2019\')\]]*(?=\s|$)')


@dataclass(frozen=True)
class Sentence:
    checksum: str
    title: str
    chapter: int
    start: int
    end: int
    text: str
    words: frozenset[str]
    occurrences: tuple[str, ...]
    author: str = ''


def prose_ranges(html, plain):
    """Locate prose paragraphs in rendered text without indexing navigation."""
    tree = fromstring(html)
    position = 0
    for node in tree.xpath('//p'):
        ancestry = (node, *node.iterancestors())
        if any(str(item.tag).lower() in ('nav', 'header', 'footer', 'aside',
                                         'ul', 'ol', 'li') or
               any(label in ('nav', 'navigation', 'toc', 'table-of-contents')
                   for label in (item.get('class', '') + ' ' +
                                 item.get('role', '')).lower().split()) or
               'hidden' in item.attrib or
               'display:none' in item.get('style', '').replace(' ', '').lower()
               for item in ancestry):
            continue
        tokens = re.findall(r'\S+', node.text_content())
        if not tokens:
            continue
        pattern = r'\s+'.join(re.escape(token) for token in tokens)
        match = re.search(pattern, plain[position:])
        if match is not None:
            start = position + match.start()
            end = position + match.end()
            position = end
            yield start, end


def sentences(checksum, title, chapter, plain, direct_outputs, author='',
              cancelled=lambda: False, ranges=None):
    """Yield complete prose sentences and exact direct-output matches."""
    blocks = ranges if ranges is not None else (
        (match.start(), match.end()) for match in re.finditer(r'[^\n\r]+', plain))
    for block_start, block_end in blocks:
        if cancelled():
            raise InterruptedError('drill indexing cancelled')
        text = plain[block_start:block_end]
        start = 0
        for ending in _END.finditer(text):
            prefix = text[start:ending.end()]
            before = text[:ending.start()]
            depth = 0
            for character in text[start:ending.start()]:
                if character in '([':
                    depth += 1
                elif character in ')]':
                    depth = max(0, depth - 1)
            if depth:
                continue
            opens = prefix.count('“')
            closes = prefix.count('”')
            if opens > closes or prefix.count('"') % 2:
                continue
            if closes > opens:
                start = ending.end()
                continue
            following = text[ending.end():].lstrip()
            if ending.group()[-1] in '\"\u201d\u2019' and following and \
               following[0].islower():
                continue
            word = re.search(r'([A-Za-z.]+)$', before)
            if text[ending.start()] == '.' and word and (
                    word.group(1).lower().strip('.') in _ABBREVIATIONS or
                    (len(word.group(1).strip('.')) == 1 and
                     word.group(1).strip('.') != 'I')):
                continue
            trimmed = prefix.strip()
            if not trimmed or not WORD_RE.search(trimmed):
                start = ending.end()
                continue
            left = block_start + start + len(prefix) - len(prefix.lstrip())
            right = left + len(trimmed)
            occurrences = tuple(direct_outputs[token.group()] for token in
                                WORD_RE.finditer(trimmed)
                                if token.group() in direct_outputs)
            yield Sentence(checksum, title, chapter, left, right, trimmed,
                           frozenset(occurrences), occurrences, author)
            start = ending.end()


def build_candidates(chapters, direct_outputs, cancelled=lambda: False):
    """Index attributed rendered chapters, excluding non-prose HTML blocks."""
    for checksum, title, chapter, plain, author, html in chapters:
        ranges = prose_ranges(html, plain)
        yield from sentences(checksum, title, chapter, plain, direct_outputs,
                             author, cancelled, ranges)


def select_sentences(state, eligible, candidates, day, cancelled=lambda: False,
                     recent=()):
    """Rank attributed sentences and split the initial budget from reserve."""
    candidates = list(candidates)
    counts = Counter(word for sentence in candidates
                     for word in sentence.occurrences)
    due = select_due(state, eligible, eligible, counts, day)
    order = select_due(state, eligible, counts, counts, day)
    missing = set(due) - set(counts)
    remaining = set(order)
    recent = set(recent)
    chosen = []
    seen = set()
    while remaining:
        if cancelled():
            raise InterruptedError('drill indexing cancelled')
        target = next(word for word in order if word in remaining)
        choices = [s for s in candidates if target in s.words and s.text not in seen]
        if not choices:
            remaining.remove(target)
            continue
        selected = min(choices, key=lambda s: (
            s.text in recent, -len(s.words & remaining) / max(1, len(s.text)),
            len(s.text), s.checksum, s.chapter, s.start))
        chosen.append(selected)
        seen.add(selected.text)
        remaining.difference_update(selected.words)
    relevant = set(order)
    extras = sorted((sentence for sentence in candidates
                     if sentence.words & relevant and sentence.text not in seen),
                    key=lambda sentence: (
                        sentence.text in recent,
                        -len(sentence.words & relevant) / max(1, len(sentence.text)),
                        len(sentence.text), sentence.checksum, sentence.chapter,
                        sentence.start))
    rate = median(state.paces) if state.paces else 180
    reserve_limit = 60 * rate
    queued = sum(len(sentence.text) for sentence in chosen)
    for sentence in extras:
        if cancelled():
            raise InterruptedError('drill indexing cancelled')
        if queued >= reserve_limit:
            break
        if sentence.text not in seen:
            chosen.append(sentence)
            seen.add(sentence.text)
            queued += len(sentence.text)
    budget = 15 * rate
    initial = []
    reserve = []
    length = 0
    for sentence in chosen:
        if length < budget:
            initial.append(sentence)
            length += len(sentence.text)
        else:
            reserve.append(sentence)
    return initial, reserve, missing, dict(counts)
