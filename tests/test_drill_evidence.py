"""The approved drill plan only scores finalized, intact wrong outputs."""
from retype.services.drill_evidence import DrillEvidence


def feed(evidence, word, times, expected=('the', 'the')):
    text = ''
    for character, timestamp in zip(word, times):
        evidence.before_key(text, len(text), False, character, timestamp,
                            expected if not text else None)
        text += character
        evidence.changed(text)
        assert evidence.edited(text) is None
    return text


def delimiter(evidence, text, timestamp):
    evidence.before_key(text, len(text), False, ' ', timestamp)
    evidence.changed(text + ' ')
    return evidence.edited(text + ' ')


def test_approved_plan_records_only_intact_rapid_known_substitution():
    evidence = DrillEvidence({'the': 'the', 'and': 'and'})
    text = feed(evidence, 'and', (0, 10, 20))
    assert delimiter(evidence, text, 30) == ('the', 'and')
    text = feed(evidence, 'and', (100, 200, 300))
    assert delimiter(evidence, text, 400) is None
    text = feed(evidence, 'The', (500, 510, 520))
    assert delimiter(evidence, text, 530) is None


def test_approved_plan_rejects_cleanup_and_unconfirmed_programmatic_edits():
    evidence = DrillEvidence({'the': 'the', 'and': 'and'})
    text = feed(evidence, 'and', (0, 10, 20))
    evidence.before_key(text, len(text), False, '\b', 30)
    evidence.changed('an')
    evidence.edited('an')
    evidence.before_key('an', 2, False, 'd', 40)
    evidence.changed('and')
    evidence.edited('and')
    assert delimiter(evidence, 'and', 50) is None
    evidence.before_key('', 0, False, 'a', 60, ('the', 'the'))
    evidence.changed('a')
    evidence.before_key('a', 1, False, 'n', 70)
    evidence.changed('an')
    evidence.edited('an')
    evidence.before_key('an', 2, False, 'd', 80)
    evidence.changed('and')
    evidence.edited('and')
    assert delimiter(evidence, 'and', 90) is None
