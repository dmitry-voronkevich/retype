"""Exact output spellings and the chord routes that can produce them.

These are retype's English spelling rules, not a copy of a firmware grammar
or a claim that every firmware version or custom layout behaves identically.
"""
from dataclasses import dataclass
from enum import Enum
import re
from typing import Iterator

from retype.services.chords import Chord, WORD_RE


class ChordModifier(Enum):
    PLURAL = ('Rdown', 'plural / -s', 'R↓')
    PRESENT = ('Ldown', 'present tense (-ing)', 'L↓')
    PAST = ('Lleft', 'past tense', 'Lleft')
    COMPARATIVE = ('Rright', 'comparative', 'Rright')
    CAPITALIZE = ('Shift', 'initial capital', 'Shift')

    def __init__(self, notation: str, description: str, glyph: str) -> None:
        self.notation = notation
        self.description = description
        self.glyph = glyph


@dataclass(frozen=True)
class ChordRoute:
    base_key: str
    chord: object
    modifier: ChordModifier | None = None


ChordRoutes = dict[str, tuple[ChordRoute, ...]]


_PLURAL_BASES = frozenset(
    'be box child city class do echo foot fox go glass have man match mouse '
    'person play shop study tooth watch woman work'.split())
_PRESENT_BASES = frozenset(
    'be begin come do eat get go have make move plan play read run say see '
    'shop sit stop study take work write'.split())
_PAST_BASES = frozenset(
    'am are be begin come do eat get go has have is make move plan play read '
    'run say see shop sit stop study take work write'.split())
_S_FORMS = {
    'be': 'is', 'do': 'does', 'go': 'goes', 'have': 'has',
    'child': 'children', 'foot': 'feet', 'man': 'men', 'mouse': 'mice',
    'person': 'people', 'tooth': 'teeth', 'woman': 'women',
}
_PAST_FORMS = {
    'am': 'was', 'are': 'were', 'be': 'was', 'begin': 'began',
    'come': 'came', 'do': 'did', 'eat': 'ate', 'get': 'got', 'go': 'went',
    'has': 'had', 'have': 'had', 'is': 'was', 'make': 'made', 'read': 'read',
    'run': 'ran', 'sit': 'sat', 'say': 'said', 'see': 'saw', 'take': 'took', 'write': 'wrote',
}
_COMPARATIVES = {
    'bad': 'worse', 'big': 'bigger', 'far': 'farther', 'good': 'better',
    'happy': 'happier', 'small': 'smaller',
}
_DOUBLE_FINAL = frozenset(
    'begin big drop fit get hot nod plan run sad shop sit stop win'.split())
_ENGLISH_WORD = re.compile(r'[a-z]{2,}')
_CONSONANT_Y = re.compile(r'[^aeiou]y$')


def _s_form(word: str) -> str:
    if word in _S_FORMS:
        return _S_FORMS[word]
    if _CONSONANT_Y.search(word):
        return word[:-1] + 'ies'
    if word.endswith(('ch', 'sh', 's', 'x', 'z')) or word == 'echo':
        return word + 'es'
    return word + 's'


def _ing_form(word: str, stem: str) -> str:
    if word == 'be':
        return 'being'
    if word.endswith('ie'):
        return word[:-2] + 'ying'
    if word.endswith('e') and not word.endswith(('ee', 'oe', 'ye')):
        return word[:-1] + 'ing'
    return stem + 'ing'


def _inflections(base: str) -> Iterator[tuple[str, ChordModifier]]:
    """Yield single-modifier variants, preserving initial case."""
    word = base.lower()
    if 'a' <= base[0] <= 'z':
        yield base[0].upper() + base[1:], ChordModifier.CAPITALIZE
    if not _ENGLISH_WORD.fullmatch(word) or base[1:] != word[1:]:
        return
    stem = word + word[-1] if word in _DOUBLE_FINAL else word
    y_stem = word[:-1] + 'i' if _CONSONANT_Y.search(word) else stem
    forms = []
    if word in _PLURAL_BASES:
        forms.append((_s_form(word), ChordModifier.PLURAL))
    if word in _PRESENT_BASES:
        forms.append((_ing_form(word, stem), ChordModifier.PRESENT))
    if word in _PAST_BASES:
        forms.append((
            _PAST_FORMS.get(word, y_stem + ('d' if word.endswith('e') else 'ed')),
            ChordModifier.PAST))
    if word in _COMPARATIVES:
        forms.append((_COMPARATIVES[word], ChordModifier.COMPARATIVE))
    for form, modifier in forms:
        if form != word:
            yield (form if base == word else form.capitalize()), modifier


def build_chord_routes(chords: dict[str, object]) -> ChordRoutes:
    """Index exact spellings. Direct routes precede one-modifier routes.

    The existing shortest direct chord remains first. A derived route always
    refers to a real loaded chord, never to the output of another modifier.
    """
    routes: dict[str, list[ChordRoute]] = {}
    derived: dict[str, list[ChordRoute]] = {}
    for key, primary in sorted(chords.items()):
        others = primary.alternatives if isinstance(primary, Chord) else ()
        for chord in (primary, *others):
            output = (chord.output if isinstance(chord, Chord) else None) or key
            if not WORD_RE.fullmatch(output):
                continue
            routes.setdefault(output, []).append(ChordRoute(key, chord))
            for form, modifier in _inflections(output):
                derived.setdefault(form, []).append(
                    ChordRoute(key, chord, modifier))
    for output, alternatives in derived.items():
        routes.setdefault(output, []).extend(alternatives)
    return {output: tuple(choices) for output, choices in routes.items()}
