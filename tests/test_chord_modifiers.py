import pytest

from retype.services.chord_modifiers import ChordModifier, build_chord_routes
from retype.services.chords import build_chords


def _chords(*entries):
    return build_chords([(list(map(ord, keys)), list(map(ord, word)))
                         for keys, word in entries], None)


@pytest.mark.parametrize(('base', 'output', 'modifier', 'notation'), [
    ('box', 'boxes', ChordModifier.PLURAL, 'Rdown'),
    ('city', 'cities', ChordModifier.PLURAL, 'Rdown'),
    ('do', 'does', ChordModifier.PLURAL, 'Rdown'),
    ('play', 'plays', ChordModifier.PLURAL, 'Rdown'),
    ('work', 'working', ChordModifier.PRESENT, 'Ldown'),
    ('run', 'running', ChordModifier.PRESENT, 'Ldown'),
    ('make', 'making', ChordModifier.PRESENT, 'Ldown'),
    ('begin', 'beginning', ChordModifier.PRESENT, 'Ldown'),
    ('study', 'studied', ChordModifier.PAST, 'Lleft'),
    ('sit', 'sat', ChordModifier.PAST, 'Lleft'),
    ('move', 'moved', ChordModifier.PAST, 'Lleft'),
    ('small', 'smaller', ChordModifier.COMPARATIVE, 'Rright'),
    ('big', 'bigger', ChordModifier.COMPARATIVE, 'Rright'),
    ('happy', 'happier', ChordModifier.COMPARATIVE, 'Rright'),
    ('good', 'better', ChordModifier.COMPARATIVE, 'Rright'),
    ('work', 'Work', ChordModifier.CAPITALIZE, 'Shift'),
])
def test_modifier_variants_reference_the_loaded_base(base, output, modifier, notation):
    chords = _chords((base[:2], base))
    route, = build_chord_routes(chords)[output]
    assert route.chord is chords[base]
    assert route.base_key == base
    assert route.modifier is modifier
    assert modifier.notation == notation


def test_regular_spelling_routes_are_supported_without_generic_fallbacks():
    chords = _chords(('sh', 'shop'), ('wk', 'work'), ('bg', 'begin'),
                     ('si', 'sit'))
    routes = build_chord_routes(chords)

    assert routes['beginning'][0].modifier is ChordModifier.PRESENT
    assert routes['beginning'][0].chord is chords['begin']
    assert routes['sat'][0].modifier is ChordModifier.PAST
    assert routes['sat'][0].chord is chords['sit']
    assert routes['shopping'][0].modifier is ChordModifier.PRESENT
    assert routes['shopping'][0].chord is chords['shop']
    assert routes['shopped'][0].modifier is ChordModifier.PAST
    assert routes['shopped'][0].chord is chords['shop']
    assert 'begining' not in routes
    assert 'sitted' not in routes
    assert 'shoping' not in routes
    assert 'shoped' not in routes
    assert 'worker' not in routes


def test_direct_first_and_past_tense_alternatives_depend_on_loaded_chords():
    chords = _chords(('di', 'did'), ('do', 'do'), ('had', 'had'), ('has', 'has'))
    routes = build_chord_routes(chords)
    assert [(r.chord, r.modifier) for r in routes['did']] == [
        ('d+i', None), ('d+o', ChordModifier.PAST)]
    assert [(r.chord, r.modifier) for r in routes['had']] == [
        ('h+a+d', None), ('h+a+s', ChordModifier.PAST)]

    del chords['do']
    del chords['had']
    routes = build_chord_routes(chords)
    assert [(r.chord, r.modifier) for r in routes['did']] == [('d+i', None)]
    assert [(r.chord, r.modifier) for r in routes['had']] == [
        ('h+a+s', ChordModifier.PAST)]
    assert 'doing' not in routes


def test_exact_case_and_distinct_direct_triggers_are_preserved():
    chords = _chords(('wok', 'work'), ('wk', 'work'), ('kw', 'work'),
                     ('wr', 'Work'))
    assert chords['work'] == 'w+k'  # ordinary mode keeps the same primary
    routes = build_chord_routes(chords)
    assert [(r.chord, r.modifier) for r in routes['work']] == [
        ('w+k', None), ('w+o+k', None)]
    assert [(r.chord, r.modifier) for r in routes['Work']] == [
        ('w+r', None), ('w+k', ChordModifier.CAPITALIZE),
        ('w+o+k', ChordModifier.CAPITALIZE)]
    assert 'WORK' not in routes
    assert 'WOrk' not in routes
    assert 'Workings' not in routes  # no variants of variants
    assert routes['Working'][0].chord == 'w+r'