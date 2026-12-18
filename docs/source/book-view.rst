Book View
=========

.. image:: ../_static/img/bookview.png 
           :alt: retype’s Book View with the book The Yellow Wallpaper
           :align: center

1. Toolbar
    The bar at the top of the view, which contains :ref:`common Book-View-specific actions <toolbar-actions>`.
2. Cursor
    Represents the current position in the text.
3. Display
    The main book display which contains the text to be typed, with the text already typed highlighted in yellow.
4. :ref:`modeline`
    The bar at the bottom of the view, which contains some information about the book and the current position therein.
5. :ref:`stats-dock`
    A collapsible and resizeable dock which displays statistics on the user’s typing rate in WPM (words per minute).

.. _toolbar-actions:

Toolbar actions
---------------

- Back to shelves
   Return to :doc:`shelf-view`.
- Cursor position
   Go to the cursor position. Hold :kbd:`Command` on macOS or :kbd:`Ctrl` on Windows/Linux to instead move cursor to your current position.
- Previous chapter
   Go to the previous chapter. Hold :kbd:`Command` on macOS or :kbd:`Ctrl` on Windows/Linux to move cursor with you as well.
- Next chapter
   Go to the next chapter. Hold :kbd:`Command` on macOS or :kbd:`Ctrl` on Windows/Linux to move cursor with you as well.
- Skip line
   Move cursor to the next line.
- Increase font size
   Increase the Display’s font size.
- Decrease font size
   Decrease the Display’s font size.

..
   possibly should be generated from the dict in book_view as well, like the console commands? the issue is the tooltip there needs to be short while here we could have more information. however, i could simply add there a 'desc' attr with a longer description and use that.

Most of these actions have corresponding :ref:`console-commands`.

The font size can also be increased or decreased using the mousewheel while holding :kbd:`Command` on macOS or :kbd:`Ctrl` on Windows/Linux.

.. _modeline:

Modeline
--------

.. image:: ../_static/img/modeline.png 
           :alt: retype’s Modeline
           :align: center

1. Line position
    The line position of the cursor in the current chapter.
2. Cursor position
    The raw cursor position in the current chapter.
3. Book title
    The title of the book currently loaded.
4. Percentage completed
    How far through the book the cursor is located.
5. Chapter position (view)
    The chapter position of the chapter currently viewed.
6. Chapter position (cursor)
    The chapter position of the cursor.

.. _stats-dock:

Stats Dock
----------

The Stats Dock is the graph above the Modeline. It can be resized or collapsed using the drag handle above it. It contains the following main elements:

#. PB
    The personal best WPM (words per minute) typing speed achieved in the current session.
#. Current
    The current typing speed in WPM.
#. Rectangles
    Each rectangle’s height represents the WPM achieved as a proportion of the PB. New rectangles appear on the right; the right-most rectangle represents the current WPM.
#. Dashed lines
    Dashed lines appear every 50 WPM and are there to help gauge the WPM each rectangle represents. For example, a rectangle whose height matches the first dashed line from the bottom represents 50 WPM.
#. Chords
    The ``Chords: N`` label and green chart segments represent validated rapid, correct known words at the book cursor. Timing-only observations are retained only as internal diagnostics and never affect this user-facing count.

The Stats Dock updates on every letter typed correctly.

Keyboard-only chord feedback
----------------------------

The keyboard-only heuristic watches ordinary Qt keyboard events that retype
already receives. Timing-only observations are internal diagnostics; they are
not displayed as chord successes and never affect the ``Chords`` count or green
chart segments.

After a word delimiter (including punctuation or Return), or when automatic
line completion survives the edit, a validated rapid, correct known chord word
at the current book cursor is announced in the application status bar as
``Chord detected: WORD``. The word must match an eligible chord hint and the exact book word, and each
surviving character must be no more than 35 milliseconds apart
with a total span no greater than 120 milliseconds. CharaChorder-style
incorrect prefixes followed by Backspace cleanup are accepted only when the
final surviving word meets those conditions. Pastes, selection replacement,
IME-like or programmatic edits, ambiguous timing resets, and uncorrected
prefixes fail closed.

Chordable words in the active lesson keep their dotted underlines. A validated
success retains the green underline. A completed active-lesson word without
such a success uses a red underline (the separate ``BookView.Highlighting.NotChorded``
theme color). Untyped
words retain their ambient green hint; non-chordable text is unchanged.
Case-tolerant
typing may advance past a capitalization mismatch, but it cannot turn that
mismatch into a chord success. Backtracking into a word clears its previous
outcome so retyping can establish a new one. Outcomes are local to the
displayed chapter and are not saved or inferred from previously saved book
progress.

Word positions are indexed when the chapter is loaded. Typing updates only
crossed word ends, and a validated event recolors only its word; lesson changes
add or remove only the affected dictionary words. These updates do not
rebuild the chapter's chord overlay on each keystroke.

Detection messages remain visible for 1.2 seconds and are coalesced within a
150-millisecond burst, so rapid events do not make the status bar unreadable.
These are transient overlays: when they expire, the current sticky message is
restored. The current application or device status is the initial sticky
message. When a validated event changes lesson progress, the status bar instead
reports ``Chord learned: WORD`` and/or ``New chord to learn: WORD``. Progression
messages replace the previous sticky message and remain visible until a later
progression milestone replaces them; subsequent application or device status
updates do not displace them. Console clears, automatic completion, navigation,
and statistics resets do not control this feedback.

This is a bounded timing heuristic for the observed study conditions, not a
device detector or attribution claim. A fast ordinary typist or macro can
receive the same feedback, notably for a valid short known word such as ``at``;
slower, interrupted, or mixed output can miss it. The detector uses no USB,
serial, HID, Web Serial, raw-device, or device-companion live-key access. A
device snapshot read may provide its chord dictionary, either at startup or on
demand from the :doc:`customisation-dialog`; it never attributes typed keys to
the device.

Session-only chord mastery statistics
-------------------------------------

``ChordMasteryTracker`` is a domain service that separately consumes only
``ValidatedChord`` results. It retains per-dictionary-key successful-use
counts, word identities, timing summaries, and final event position data for
the current session, and emits debug console logs for progress and threshold
transitions. It does not store data, change lesson selection, or drive a UI.
Timing-only observations and ordinary typed characters never enter these
statistics.

Adaptive chord lessons
----------------------

When a chord dictionary is loaded, retype normally teaches at most five
incomplete chords in a chapter. Chords with recorded progress are presented
before unseen chords; unseen chords are then ordered by how often their words
occur in that chapter. A completed target remains available to the hint bar,
but does not use one of the teaching places. The cumulative validated-use
counts are stored as ``chord-mastery.json`` beside ``save.json`` in the user
directory, so they survive application sessions. Manual mastered/unmastered
overrides are stored there too and win over the measured progress until they
are restored.

To opt out, open Customisation, choose **Chords & CharaChorder**, and uncheck
**Limit number of chords per lesson**. This restores the full loaded chord list;
when the limit is enabled, **Chords introduced per lesson** controls how many
incomplete chords are taught. Changing either setting or the loaded dictionary
refreshes the current chapter's underlines and hints immediately. With no
loaded dictionary, ordinary typing is unchanged and no chord lesson is active.

A lesson target completes after ten validated successes. This is curriculum
progress, not a claim that a chord device made the entry: the available event
reports a rapid character stream but cannot distinguish a fast typist or macro.
The session tracker therefore continues to report this as a mastery candidate,
not direct-entry evidence. Corrupt or newer ``chord-mastery.json`` formats are
never overwritten; retype logs the problem and treats the run as having no
stored progress. In a valid file, malformed individual entries are ignored for
selection but preserved when other progress is saved.

.. _chord-modifier-hints:

Chord modifier hints
--------------------

Turn on **Learn chord modifiers** under **Chords & CharaChorder** in
Customisation to practice modifier forms. The same dotted underline marks
words you can produce from an active lesson chord with a modifier. Those
spellings also count toward the base chord's frequency when choosing a
lesson. They are not separate mastery targets, and a modifier-only word does
not count toward a base chord's mastery: timing cannot determine which route
produced the word.

Read ``chord | [action]`` as the base chord followed by a modifier keycap.
For example, a loaded ``d+o`` for ``do`` gives ``d+o | [L←]`` for ``did``.
A loaded ``has`` chord also gives a past-tense route to ``had``. A direct
chord, if available, is shown first.

An indexed triangle such as ``▾2`` beside a hint means that hint has multiple
routes; the number is its position among visible hints, not the number of
routes. Multiple direct chords are available even when modifier learning is
off; the setting controls only inferred modifier routes. Hold **Alt**
(**Option** on macOS) or **Alt+A** for the first visible hint, **Alt+2** or
**Alt+T** for the second, and **Alt+3** or **Alt+4** for
later hints. Release the number or letter to return to the first hint, or
release Alt to restore the upcoming hints. If the selected hint has only one
route, the upcoming hints stay visible. The A/T aliases may depend on your
keyboard layout; numeric shortcuts remain available.

Keycaps show ``[R↓]`` for right pinky down (plural and other ``-s`` forms),
``[L↓]`` for left pinky down (present participles), ``[L←]`` for left pinky
left (past tense), ``[R→]`` for right pinky right (comparative), and
``[⇧ Shift]`` for initial capitals. The down arrows mean tilting the pinky
switches toward you, not pressing them into the device. The action legend and
accessible descriptions spell out these meanings even when a symbol is hard
to read. Custom layouts can map actions differently. retype does not rewrite a
word for you.

This is limited English spelling support, not a complete firmware dictionary.
retype uses its own spelling rules and a small, explicitly supported set of
common base forms. The
`CCOS grammar tables <https://github.com/CharaChorder/CCOS-firmware/tree/main/grammar>`_
are publicly viewable, but no redistribution license or permission was found,
so their contents are not bundled with retype. Only single-modifier routes from loaded
chords are inferred; combinations of several modifiers are not inferred.

Daily Drill
-----------

From the shelf or an open book, with learned direct-output chords loaded, choose
**File → Daily Drill** to practise due words in excerpts from the configured local EPUB shelf.
Retype shows the source book, author and chapter for each excerpt. Later
chapters are eligible and may contain spoilers. Sentence indexing and review
history stay local.

The drill shows chord hints throughout. Validated hinted reviews keep their
current spacing; a rapid, intact different known output at a word delimiter may
be recorded as a probable substitution. These observations do not identify a
physical chord and are not a complete mistake count. **Review details** shows
today's result, the next review date, usable-sentence frequency, lifetime
validated uses, recent outcomes and recorded probable substitutions. Words
without a usable local sentence remain due. If a source could not be read,
**Words not found** lists unconfirmed matches instead of claiming they are absent.

The timer starts with typing and stops after 15 active minutes. It pauses on
focus loss, after 30 seconds of inactivity, and with **Pause**; typing resumes
the clock after focus or idle pauses. **Return to book** or **Return to shelf**
saves the current sentence checkpoint and restores the previous view and typing
draft. Opening the drill again on the same local day resumes from the last complete sentence
with the remaining time. Skip, fill and cursor or chapter navigation are
disabled during a drill. Ordinary book progress is stored separately from drill
review state.
