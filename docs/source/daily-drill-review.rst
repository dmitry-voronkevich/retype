:orphan:

Daily drill review state
========================

The review scheduler is a domain service; it does not yet expose a drill in the
application. Its caller joins the normalized **direct-output** keys of loaded
chords with ``ChordMasteryProgress.all_progress()`` using ``learned_words``.
Manual mastery overrides remain authoritative. Modifier-only forms do not
supply direct-output keys. Missing keys leave review history intact but are not
eligible. Existing mastery data is neither migrated nor interpreted as review
history.

``select_due`` orders only eligible, representable words. The first and every
fourth position reserve a place for the least recently offered word; remaining
positions order by due date, recent probable-miss rate and power-of-two corpus
frequency band. The caller records an offer with ``offered`` only when the
cursor reaches a target. It does not record one merely by planning a sentence.
Unvisited words remain due.

``score`` accepts one known outcome per normalized word and local calendar day.
Clean, unaided validation advances the 1/3/7/14/30-day ladder. A hinted
validation preserves the rung and schedules its current interval, capped at
seven days. A probable miss resets the ladder and is due tomorrow. Unknown
attempts change nothing. A caller must classify a probable miss conservatively
at a finalized editor token, including direct-output, timing and provenance
checks; this service does not classify keystrokes. Visible hints selected for
the initial drill mean those validated attempts are hinted, not clean.

``DrillReviewStorage`` writes a separate versioned ``daily-drill.json`` with an
atomic replacement. It retains up to eight scored outcomes per word, up to 128
normalized substitution pairs, five usable pace samples and a JSON day-plan
checkpoint supplied by the integration. The pair limit retains the most
recently observed pairs; an evicted pair's older count is lost. The integration owns the checkpoint's
schema and must include the local day, selected sentences, elapsed active time
and last completed sentence. Unsupported or unreadable files stay untouched.
Retype instances serialize the final change check and replacement with a
per-file lock; an external editor that does not use this lock can still race
that check. Callers must surface ``error`` when loading or saving fails. A
store instance must be loaded before use; save also checks an existing file before its first
write. This state does not touch book progress or ``chord-mastery.json``.
