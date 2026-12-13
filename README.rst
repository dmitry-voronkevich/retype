retype: practice your own chords while typing books
===================================================

retype is a free typing-practice app for reading EPUB books. This independent
community fork adds chord hints and adaptive lessons; it is not an official
CharaChorder product. It builds on `upstream retype <https://github.com/plu5/retype>`_
by plu5 and its contributors.

Download
--------

A beginner-ready fork installer is **not available yet** for either Apple
silicon Macs or Windows 11 x64 PCs. Neither platform has completed the release
and first-lesson checks. Other platforms are not offered as verified downloads.
Do not use GitHub's “Source code” ZIP as an installer; upstream releases are a
different build and do not contain this fork's chord features.

First lesson
------------

Once a verified package is offered, check your computer first: on a Mac, open
**Apple menu → About This Mac** and look for **Chip**; on Windows, open
**Settings → System → About** and look for **System type**. Then:

1. Download the matching fork package. On Mac, open the DMG, drag retype to
   Applications, and open it there. On Windows, open the signed installer and
   start retype from the Start menu.
2. Open a bundled book such as *The Yellow Wallpaper*. Type the highlighted
   text on an ordinary keyboard; no device is needed. Quit and reopen to
   return to your reading.
3. For chord hints, connect the Two S3 as described below. A dotted underline
   marks an active lesson word. The hint banner shows word-order and
   profile-A device-order rows. Type a known chord when its word appears.
   The status bar may report “Chord detected”; this is timing-based feedback,
   not proof of which device or keys were used.

If your computer blocks the app or shows an unexpected publisher, stop; do
not disable security protections. Package and publisher details will accompany
verified downloads.

Screenshots
-----------

.. figure:: docs/_static/img/fork-shelf.png
   :alt: The book shelf with five bundled books, including The Yellow Wallpaper.

   Choose a bundled book from the shelf. This is a source-build screenshot,
   not evidence of a packaged release.

.. figure:: docs/_static/img/bookview.png
   :alt: An annotated book view with highlighted text, cursor and status dock.

   The book view shows where to type and displays reading progress. This older
   reference image does not show the fork's chord hints.

Device setup and limits
-----------------------

.. list-table:: Device and evidence
   :header-rows: 1

   * - Device
     - Firmware / profile
     - Evidence
   * - CharaChorder Two S3
     - CCOS 3.0.0, profile A
     - Identity and profile-A keymap recorded; full import and lesson on a
       packaged release not yet verified.

The reader targets Two S3, CCOS 3.x and profile A; other models, firmware
versions and profiles have not been established as supported. The device
snapshot is read-only and does not change firmware or your chord library.
Use the `CharaChorder Device Manager <https://manager.charachorder.com/>`_ to
check firmware and layout, then close it so it releases the port. Connect a
data-capable USB cable and wait for the load status. If the device was not
connected at startup, open **Preferences** or **Customisation** → **Chords &
CharaChorder** → **Load chords now**. Choose a chapter containing a word in
your saved chord map. Modifier hints are off by default; see the
`Book View reference <docs/source/book-view.rst>`_ for more.

Troubleshooting and help
------------------------

* **Device not found:** Check the model, firmware, profile A and data cable.
  Close other device tools, reconnect and select **Load chords now**. A failed
  load leaves ordinary typing usable and does not replace the existing map.
* **No hints after loading:** Check that the device has saved word chords and
  that one appears in the current chapter. If a key hint differs, check the
  device's profile and layout.
* **No detection:** Continue typing. Detection uses timing of ordinary keyboard
  events; a genuine slow chord can be missed and fast ordinary typing can
  count. It cannot confirm a physical chord or device.
* **Blocked install or unexpected publisher:** Stop instead of bypassing the
  warning. Ask for help at the `fork issue tracker <https://github.com/dmitry-voronkevich/retype/issues>`_.

Keep diagnostics local unless you choose to share them. Do not share a full
chord map or raw DEBUG log: it can contain personal phrases. Redact private
text, paths and identifiers from a status message or screenshot before sharing.
For help, open an issue on the `fork issue tracker <https://github.com/dmitry-voronkevich/retype/issues>`_
or use **Help → Report issue** in the app. For a support request, include only:
app version; OS version and architecture;
device model, firmware and profile; the symptom; steps to reproduce; and a
redacted status or error message. Do not send fork-specific bugs to upstream.

Demo
----

A captioned walkthrough of the verified release is planned; no recording is
available yet. The `demo script and transcript <docs/demo-script.rst>`_ describe
what it should show, including the hardware and verification limits.

.. _documentation: docs/source/index.rst

Developer setup
---------------

The following instructions are for contributors, not a beginner installer.

Build instructions
^^^^^^^^^^^^^^^^^^

#. Get a local copy of this repository: either clone it or download and extract `ZIP of latest <https://github.com/dmitry-voronkevich/retype/archive/refs/heads/main.zip>`_
#. Install `uv <https://docs.astral.sh/uv/>`_ and a supported Python (3.10--3.14).
#. From the repository root, run ``uv sync --locked --all-groups`` in the isolated project environment.
#. On macOS, run ``./scripts/build-macos-dmg.sh``. The script invokes
   PyInstaller through ``uv run --locked --group build``, builds
   ``dist/retype.app``, and creates ``dist/retype.dmg`` containing the app and
   an Applications shortcut. The image uses the architecture of the Mac that
   builds it.

The DMG is not Developer ID-signed or notarized. A public release still needs
the release owner to apply its chosen code-signing and notarization policy.

Running from sources
^^^^^^^^^^^^^^^^^^^^

#. Get a local copy of this repository: either clone it or download and extract `ZIP of latest <https://github.com/dmitry-voronkevich/retype/archive/refs/heads/main.zip>`_
#. Install ``uv`` and a supported Python (3.10--3.14).
#. From the repository root, run ``uv sync --locked`` in the isolated project environment.
#. Run ``uv run --locked bin/retype``. On Windows, you can simply double-click on ``bin/retype.pyw``. From a console, you can run ``uv run --locked python bin/retype``.

Dependencies
^^^^^^^^^^^^

**Required:**

- Python 3.10--3.14 (the declared range is ``>=3.10,<3.15``)
- ``PyQt5``
- ``ebooklib``
- ``tinycss2``

Install these from the locked ``pyproject.toml`` contract with ``uv sync --locked``;
do not install them into global Python. See ``CONTRIBUTING.md`` for the macOS
contributor and native visual-evidence workflow.

**Optional:**

- ``pywin32`` -- Windows-only. This is only used for optionally hiding the System Console window.
- ``pytest`` and ``pytest-qt`` -- to run pure and offscreen GUI tests
- ``pyinstaller`` and ``setuptools`` -- to build retype
- ``Sphinx`` and ``sphinx-rtd-theme`` -- to build the docs locally

Getting started
^^^^^^^^^^^^^^^

When you launch retype, you should see 5 epub books that it comes with of short classic works. You can begin reading one of them by clicking on its cover or entering ``>load #`` into the console, where ``#`` is the numerical id of the book which can be seen above the cover.

Type to progress through the book. You can see your current speed in words per minute on the graph above the modeline and your personal best.

Other than typing, you can navigate the book with toolbar buttons and console commands.

You can add more library search paths and customise retype’s operation in the Customisation Dialog, which is available from the menu (Preferences on macOS) or by ``Ctrl+O`` on Windows and Linux.

CharaChorder chord library
^^^^^^^^^^^^^^^^^^^^^^^^^^

By default, *retype* loads a read-only chord snapshot at startup from a
CharaChorder Two S3 running CCOS 3.x and profile A; a complete physical import
remains unverified. You can disable startup loading or use **Load chords now** in Customisation > **Chords & CharaChorder**;
ordinary typing remains available while a load runs.

A load reports its progress and outcome in the settings dialog and status bar.
Only a complete snapshot replaces the current chord map, so unavailable,
cancelled, or failed loads preserve existing chord data. See the device
loading reference in the documentation_ for protocol and recovery details.

By default, retype limits the number of unmastered chords taught at a time, prioritising chords already in progress. Words in the active lesson are highlighted with a dotted underline, while completed chords remain available as hints. Configure the lesson limit and number of chords introduced in Customisation > **Chords & CharaChorder**; the detailed lesson and progress-storage behavior is documented in the Book View reference.

The chording-hints banner above the words you type shows the current or next known chord, followed by upcoming words with known chords. Each hint labels its word-order notation and shows a second device-order row derived from the profile-A layout. The banner is hidden when no device chord library is available.

More information on the user interface and available features can be found in the documentation_.

Keyboard-only chord feedback
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

retype reports validated rapid, correct known chord words in the application
status bar. Detection and chord-learning message lifetimes, along with the
separate keyboard-only timing observations and device-attribution limitations,
are documented in the Book View reference in the documentation_.

-----------------------------
Influences & acknowledgements
-----------------------------

- `QTodoTxt <https://github.com/QTodoTxt/QTodoTxt>`_
- `calibre 3 <https://github.com/kovidgoyal/calibre/tree/v3.48.0>`_
- `Blender <https://github.com/blender/blender>`_
- `Standard Ebooks <https://github.com/standardebooks/>`_
- `Typespeed <https://typespeed.sourceforge.net/>`_
- `Steno Jig <https://github.com/joshuagrams/steno-jig>`_
