"""Local sentence candidates for the approved daily chord drill.

Extraction accepts already-rendered chapter text so Qt objects stay on their
owning thread. Source offsets refer to that exact plain text, not EPUB bytes.
"""
from collections import Counter
from dataclasses import dataclass
from heapq import merge
import re
from statistics import median

from lxml.html import fromstring, tostring
from qt import QTextDocument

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
    # lxml otherwise moves CR entities ahead of <head>, changing Qt's rendering.
    tree = fromstring(html.replace('&#13;', '\n'))
    available = (chr(code) for code in range(0xe000, 0xf900) if chr(code) not in plain)
    try:
        left, right = next(available), next(available)
    except StopIteration:
        raise ValueError('chapter contains all available provenance markers')
    included = set()
    for index, node in enumerate(tree.xpath('//p')):
        ancestry = (node, *node.iterancestors())
        excluded = any(str(item.tag).lower() in ('nav', 'header', 'footer', 'aside',
                                                 'ul', 'ol', 'li', 'table', 'td', 'th') or
                       any(label in ('nav', 'navigation', 'toc', 'table-of-contents')
                           for label in (item.get('class', '') + ' ' +
                                         item.get('role', '')).lower().split()) or
                       'hidden' in item.attrib or
                       'display:none' in item.get('style', '').replace(' ', '').lower()
                       for item in ancestry)
        if not excluded:
            included.add(index)
        prefix = '{}{}s{}'.format(left, index, right)
        suffix = '{}{}e{}'.format(left, index, right)
        node.text = prefix + (node.text or '')
        if len(node):
            node[-1].tail = (node[-1].tail or '') + suffix
        else:
            node.text += suffix
    # Render paragraph markers so identical text in other blocks cannot claim a span.
    document = QTextDocument()
    document.setHtml(tostring(tree, encoding='unicode'))
    marked = document.toPlainText()
    marker = re.compile(re.escape(left) + r'([0-9]+)([se])' + re.escape(right))
    clean = marker.sub('', marked)
    offsets = [0] * (len(clean) + 1)
    source = target = 0
    while source < len(clean) or target < len(plain):
        if (source < len(clean) and clean[source].isspace()) or \
           (target < len(plain) and plain[target].isspace()):
            first_source, first_target = source, target
            while source < len(clean) and clean[source].isspace():
                source += 1
            while target < len(plain) and plain[target].isspace():
                target += 1
            for offset in range(first_source, source):
                offsets[offset] = min(target, first_target + offset - first_source)
            continue
        if source >= len(clean) or target >= len(plain) or clean[source] != plain[target]:
            raise ValueError('chapter rendering changed while locating prose')
        offsets[source] = target
        source += 1
        target += 1
    offsets[-1] = len(plain)
    starts = {}
    removed = 0
    for match in marker.finditer(marked):
        index = int(match.group(1))
        position = offsets[match.start() - removed]
        removed += len(match.group())
        if match.group(2) == 's':
            starts[index] = position
        elif index in included and index in starts:
            yield starts[index], position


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
            if ending.group()[-1] in '\"\u201d\u2019' and following and (
                    following[0].islower() or re.match(
                        r"(?:[A-Z][\w'-]*\s+)+(?:said|asked|replied|answered|"
                        r"whispered|shouted|cried|murmured|exclaimed)\b", following)):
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
    counts = Counter()
    for index, sentence in enumerate(candidates):
        if index % 128 == 0 and cancelled():
            raise InterruptedError('drill indexing cancelled')
        counts.update(sentence.occurrences)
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
        selected = None
        selected_key = None
        for index, sentence in enumerate(candidates):
            if index % 128 == 0 and cancelled():
                raise InterruptedError('drill indexing cancelled')
            if target not in sentence.words or sentence.text in seen:
                continue
            key = (sentence.text in recent,
                   -len(sentence.words & remaining) / max(1, len(sentence.text)),
                   len(sentence.text), sentence.checksum, sentence.chapter, sentence.start)
            if selected_key is None or key < selected_key:
                selected, selected_key = sentence, key
        if selected is None:
            remaining.remove(target)
            continue
        chosen.append(selected)
        seen.add(selected.text)
        remaining.difference_update(selected.words)
    relevant = set(order)
    def rank(sentence):
        return (sentence.text in recent,
                -len(sentence.words & relevant) / max(1, len(sentence.text)),
                len(sentence.text), sentence.checksum, sentence.chapter, sentence.start)

    chunks = []
    for start in range(0, len(candidates), 128):
        if cancelled():
            raise InterruptedError('drill indexing cancelled')
        chunks.append(sorted((sentence for sentence in candidates[start:start + 128]
                              if sentence.words & relevant and sentence.text not in seen),
                             key=rank))
    extras = merge(*chunks, key=rank)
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
