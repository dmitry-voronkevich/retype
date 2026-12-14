import logging
from qt import (QWidget, QVBoxLayout, QTextBrowser, QTextDocument, QUrl,
                QTextCursor, QTextCharFormat, QTextFormat, QPainter, QPixmap,
                QToolBar, QFont, QKeySequence, Qt, QApplication, pyqtSignal,
                QSplitter, QSize, QGuiApplication, QEvent, QKeyEvent)

from typing import TYPE_CHECKING

from retype.extras import splittext, isspaceorempty, ManifoldStr
from retype.ui.modeline import Modeline
from retype.ui.chord_hint_bar import ChordHintBar
from retype.ui.chord_highlighting import ChordHighlighting
from retype.services.chord_detection import ValidatedChord
from retype.services.chord_modifiers import build_chord_routes
from retype.services.chords import WORD_RE
from retype.services import (AdaptiveChordExposure, Autosave,
                             ChordMasteryProgress, ChordMasteryTracker,
                             DEFAULT_LESSON_CHORD_LIMIT,
                             MIN_SUCCESSFUL_USES_FOR_MASTERY)
from retype.stats import StatsDock
from retype.services.theme import theme, C, Theme
from retype.services.keymap import keymap, K, Keymap, genActions, keymapUpdate
from retype.constants import default_font_family, default_font_size
from retype.services.platform import platform_policy

logger = logging.getLogger(__name__)


def _is_macos():
    return platform_policy.is_macos


@theme('BookView.BookDisplay',
       C(fg='black', bg='#F6F1DE', sel_bg='grey', t_border='white',
         b_border='white', l_border='white', r_border='white'))
@theme('BookView.BookDisplay.Cursor', C(fg='red'))
class BookDisplay(QTextBrowser):
    keyPressed = pyqtSignal(object)
    fontChanged = pyqtSignal()

    def __init__(self,  # type: BookDisplay
                 c_highlight,  # type: C
                 font_family,  # type: str
                 font_size=default_font_size,  # type: int
                 parent=None  # type: QWidget | None
                 ):
        # type: (...) -> None
        super().__init__(parent)
        self.setObjectName('book-display')
        self._cursor = QTextCursor(self.document())  # type: QTextCursor
        self.setOpenLinks(False)
        self.setOpenExternalLinks(True)
        self._font = QFont(font_family, font_size)
        self._font_size = font_size
        self._font_family = font_family
        self.updateFont()

        self.c_display, self.c_cursor = self._loadTheme()
        self.c_highlight = c_highlight
        self.c_display.changed.connect(self.themeUpdate)
        self.themeUpdate()

        self.full_highlight = False

    def _loadTheme(self):
        # type: (BookDisplay) -> tuple[C, ...]
        return (Theme.get('BookView.BookDisplay'),
                Theme.get('BookView.BookDisplay.Cursor'))

    def themeUpdate(self):
        # type: (BookDisplay) -> None
        qss = Theme.getQss('BookView.BookDisplay').replace(
            'BookView.BookDisplay', 'QTextBrowser')
        self.setStyleSheet(qss)

    def setCursor(self, cursor):  # type: ignore[override]
        # type: (BookDisplay, QTextCursor) -> None
        self._cursor = cursor

    def updateFont(self):
        # type: (BookDisplay) -> None
        self._font.setPixelSize(self.font_size)
        self.setFont(self._font)
        self.document().setDefaultFont(self._font)
        self.fontChanged.emit()

    @property
    def font_size(self):
        # type: (BookDisplay) -> int
        return self._font_size

    @font_size.setter
    def font_size(self, val):
        # type: (BookDisplay, int) -> None
        self._font_size = val
        self.updateFont()

    @property
    def font_family(self):
        # type: (BookDisplay) -> str
        return self._font_family

    @font_family.setter
    def font_family(self, val):
        # type: (BookDisplay, str) -> None
        self._font.setFamily(val)
        self.updateFont()

    def paintEvent(self, e):
        # type: (BookDisplay, QPaintEvent) -> None
        QTextBrowser.paintEvent(self, e)
        qp = QPainter(self.viewport())

        # Draw cursor
        qp.setPen(self.c_cursor.fg())
        crect = self.cursorRect(self._cursor)
        qp.drawRect(crect)

        # Draw highlight
        qp.setPen(Qt.PenStyle.NoPen)
        qp.setBrush(self.c_highlight.bg())
        vrect = self.viewport().rect()
        if not self.full_highlight:
            under = vrect.height() - crect.y()
            vrect.setHeight(vrect.height() - under)
            w = crect.width()
            crect.setLeft(vrect.x())
            crect.setWidth(crect.width() - w)
            qp.drawRect(crect)
        qp.drawRect(vrect)

        qp.end()

    def keyPressEvent(self, e):
        # type: (BookDisplay, QKeyEvent) -> None
        self.keyPressed.emit(e)
        QTextBrowser.keyPressEvent(self, e)

    def centreAroundCursor(self):
        # type: (BookDisplay) -> None
        viewport_height = self.viewport().rect().height()
        cursor_height = self.cursorRect(self._cursor).height()
        cursor_relative_y = self.cursorRect(self._cursor).y()
        scrollbar = self.verticalScrollBar()
        scrollbar.setValue(int(
            scrollbar.value() + cursor_relative_y -
            viewport_height/2 + cursor_height/2))

    def zoomIn(self, range_=1):
        # type: (BookDisplay, int) -> None
        self.font_size += range_
        QTextBrowser.zoomIn(self, range_)
        self.updateFont()

    def zoomOut(self, range_=-1):
        # type: (BookDisplay, int) -> None
        self.font_size += range_
        QTextBrowser.zoomOut(self, range_)
        self.updateFont()

    def wheelEvent(self, e):
        # type: (BookDisplay, QWheelEvent) -> None
        if platform_policy.has_shortcut_modifier(e.modifiers()):
            if e.angleDelta().y() > 0:
                self.zoomIn()
            else:
                self.zoomOut()
        QTextBrowser.wheelEvent(self, e)


@keymap('BookView.gotoCursorPosition', K([
    platform_policy.modified_shortcut('.')]))
@keymap('BookView.switchToShelves', K())
@keymap('BookView.previousChapter', K([
    'PgUp'], {'m': [platform_policy.modified_shortcut('PgUp')]}))
@keymap('BookView.nextChapter', K([
    'PgDown'], {'m': [platform_policy.modified_shortcut('PgDown')]}))
@keymap('BookView.setChapter', K())
@keymap('BookView.skipLine', K(['Ctrl+Return']))
@keymap('BookView.fillChars', K())
@keymap('BookView.zoomIn', K([QKeySequence.StandardKey.ZoomIn]))
@keymap('BookView.zoomOut', K([QKeySequence.StandardKey.ZoomOut]))
@theme('BookView.Highlighting.Highlight', C(bg='#30ffff00'))
@theme('BookView.Highlighting.Mistake', C(fg='white', bg='red'))
@theme('BookView.Highlighting.CaseMistake', C(fg='black', bg='#ffd580'))
@theme('BookView.Highlighting.Chordable', C(fg='#1a7f37'))
@theme('BookView.Highlighting.NotChorded', C(fg='red'))
class BookView(QWidget):
    def __init__(
            self,  # type: BookView
            main_win,  # type: MainWin
            main_controller,  # type: MainController
            sdict=None,  # type: SDict | None
            rdict=None,  # type: RDict | None
            bookview_settings=None,  # type: BookViewSettings | None
            chords=None,  # type: dict[str, object] | None
            parent=None,  # type: QWidget | None
            chord_progress=None,  # type: ChordMasteryProgress | None
            adaptive_chord_lessons=True,  # type: bool
            adaptive_chord_lesson_limit=DEFAULT_LESSON_CHORD_LIMIT,  # type: int
            learn_chord_modifiers=False  # type: bool
    ):
        # type: (...) -> None
        super().__init__(parent)
        self.setObjectName('book-view')
        self._main_win = main_win
        main_win.closing.connect(self.maybeSave)
        self._controller = main_controller
        self._library = self._controller.library
        self._console = self._controller.console
        self.drill_context = None
        self.autosave = None  # type: Autosave | None
        self.loaded_chords = chords or {}
        self.chords = {}  # active lesson chords, refreshed for each chapter
        self.learn_chord_modifiers = False
        self._chord_routes = None  # type: ChordRoutes | None
        self._route_lesson_keys = None  # type: dict[str, frozenset[str]] | None
        self._active_chord_routes = None  # type: ChordRoutes | None
        self.adaptive_chord_lessons = adaptive_chord_lessons
        self.adaptive_chord_lesson_limit = max(0,
                                               int(adaptive_chord_lesson_limit))
        # These domain services have no status-bar or statistics dependencies.
        # The first is session diagnostics; the second is persisted curriculum
        # progress and supplies the lesson selector.
        self.chord_mastery = ChordMasteryTracker()
        self.chord_progress = chord_progress or ChordMasteryProgress()
        self.chord_exposure = AdaptiveChordExposure(
            self.chord_progress, self.adaptive_chord_lesson_limit)

        (self.c_highlight, self.c_mistake, self.c_case_mistake,
         self.c_chordable, self.c_not_chorded) = self._loadTheme()

        bookview_settings = bookview_settings or {}
        self.display = BookDisplay(
            self.c_highlight,
            bookview_settings.get('font', default_font_family),
            bookview_settings.get('font_size', default_font_size), self
        )  # type: BookDisplay
        self._initUI()

        self.sdict = sdict or {}
        self.rdict = rdict or {}

        self.book = None  # type: Book | None
        self._cursor = QTextCursor(self.display.document())
        self.mistake_cursor = QTextCursor(
            self.display.document())  # type: QTextCursor
        self.chapter_pos = None  # type: int | None
        self.viewed_chapter_pos = 0
        self.line_pos = None  # type: int | None
        self.cursor_pos = None  # type: int | None
        self.persistent_pos = None  # type: int | None
        self.progress = None  # type: float | None
        self.chapter_lens = None  # type: list[int] | None
        self.total_len = None  # type: int | None
        self.tobetyped_list = []  # type: list[str]

        self.mistake_format = QTextCharFormat()  # type: QTextCharFormat
        self.case_mistake_format = QTextCharFormat()  # type: QTextCharFormat
        self._case_mistake_formats = {}  # type: dict[int, QTextCharFormat]
        self.chord_highlighting = ChordHighlighting(self.display.document())

        self.c_mistake.changed.connect(self.themeUpdate)
        self.c_case_mistake.changed.connect(self.themeUpdate)
        self.c_chordable.changed.connect(self.themeUpdate)
        self.c_not_chorded.changed.connect(self.themeUpdate)
        self.themeUpdate()
        self.setLearnChordModifiers(learn_chord_modifiers)

        Keymap.notifier.changed.connect(
            lambda: keymapUpdate(self.actions, self))

    def _loadTheme(self):
        # type: (BookView) -> tuple[C, ...]
        return (Theme.get('BookView.Highlighting.Highlight'),
                Theme.get('BookView.Highlighting.Mistake'),
                Theme.get('BookView.Highlighting.CaseMistake'),
                Theme.get('BookView.Highlighting.Chordable'),
                Theme.get('BookView.Highlighting.NotChorded'))

    def themeUpdate(self):
        # type: (BookView) -> None
        self.mistake_format.setForeground(self.c_mistake.fg())
        self.mistake_format.setBackground(self.c_mistake.bg())
        self.case_mistake_format.setForeground(self.c_case_mistake.fg())
        self.case_mistake_format.setBackground(self.c_case_mistake.bg())
        # Re-apply to the currently displayed chapter so a live theme change
        #  (or chord reload) is reflected immediately.
        self.applyChordHighlighting()

    def _initUI(self):
        # type: (BookView) -> None
        self.display.anchorClicked.connect(self.anchorClicked)
        self.display.keyPressed.connect(self._controller.console.transferFocus)

        self._initToolbar()
        self._initModeline()

        self.layout_ = QVBoxLayout()
        self.layout_.setContentsMargins(0, 0, 0, 0)
        self.layout_.setSpacing(0)

        self.splitter = QSplitter()
        self.splitter.setHandleWidth(2)
        self.splitter.setOrientation(Qt.Orientation.Vertical)
        self.splitter.setContentsMargins(0, 0, 0, 0)
        self.splitter.addWidget(self.display)

        self._main_win.denoteSplitter('bookview', self.splitter)

        self.stats_dock = StatsDock(self)
        self.splitter.addWidget(self.stats_dock)
        self._main_win.maybeRestoreSplitterState('bookview')

        self.chord_hint_bar = ChordHintBar(self.chords, self)
        self._active_teaching_keys = frozenset()
        self.stats_dock.validatedChordDetected.connect(
            self._announceValidatedChordFeedback)
        self.stats_dock.validatedChordDetected.connect(
            self.chord_mastery.record)
        self.stats_dock.validatedChordDetected.connect(
            self._recordChordOutcome)
        self.stats_dock.validatedChordDetected.connect(
            self._recordChordProgress)

        self.layout_.addWidget(self.toolbar)
        self.layout_.addWidget(self.splitter)
        self.layout_.addWidget(self.modeline)
        self.layout_.addWidget(self.chord_hint_bar)
        self.setLayout(self.layout_)

    def _initToolbar(self):
        # type: (BookView) -> None
        self.toolbar = QToolBar(self)
        self.toolbar.setObjectName('book-toolbar')
        self.toolbar.setIconSize(QSize(16, 16))

        self.actions = {
            'BookView.switchToShelves':
            {
                'name': 'Back to shelves',
                'func': lambda: self.switchToShelves(),
                'widget': self.toolbar,
            },
            'BookView.gotoCursorPosition':
            {
                'name': 'Cursor position',
                'func': lambda: self.gotoCursorPosition(),
                'func_ui': lambda: self.gotoCursorPositionAction(),
                'tooltip': f'Go to the cursor position. Hold {platform_policy.shortcut_modifier_label} to move\
 cursor to your current position',
                'icon': 'cursor',
                'widget': self,
                'widget_ui': self.toolbar,
                'args_regex': '(m|move)',
                'args_func': lambda m: self.gotoCursorPosition(move=True),
            },
            'BookView.previousChapter':
            {
                'name': 'Previous chapter',
                'func': lambda: self.previousChapter(),
                'func_ui': lambda: self.previousChapterAction(),
                'tooltip': f'Go to the previous chapter. Hold {platform_policy.shortcut_modifier_label} to move\
 cursor with you as well',
                'icon': 'arrow-left',
                'args_regex': '(m|move)',
                'args_func': lambda m: self.previousChapter(move_cursor=True),
                'widget': self,
                'widget_ui': self.toolbar,
            },
            'BookView.nextChapter':
            {
                'name': 'Next chapter',
                'func': lambda: self.nextChapter(),
                'func_ui': lambda: self.nextChapterAction(),
                'tooltip': f'Go to the next chapter. Hold {platform_policy.shortcut_modifier_label} to move cursor\
 with you as well',
                'icon': 'arrow-right',
                'args_regex': '(m|move)',
                'args_func': lambda m: self.nextChapter(move_cursor=True),
                'widget': self,
                'widget_ui': self.toolbar,
            },
            'BookView.setChapter':
            {
                'func': lambda: self.setChapterAction(),
                'args_regex': r'(-?\d+|next|n|previous|prev|p)( (m|move))?',
                'args_func': lambda s: self.setChapterAction(*s.split()),
                'widget': self,
            },
            'BookView.skipLine':
            {
                'name': 'Skip line',
                'func': lambda: self.advanceLine(),
                'tooltip': 'Move cursor to next line',
                'icon': 'skip',
                'widget': self.toolbar,
            },
            'BookView.fillChars':
            {
                'func': lambda s: self.fillCharsAction(1),
                'args_regex': r'\d+',
                'args_func': lambda s: self.fillCharsAction(s),
                'widget': self,
            },
            'BookView.zoomIn':
            {
                'name': 'Increase font size',
                'func': lambda: self.display.zoomIn(),
                'icon': 't-up',
                'widget': self.toolbar,
            },
            'BookView.zoomOut':
            {
                'name': 'Decrease font size',
                'func': lambda: self.display.zoomOut(),
                'icon': 't-down',
                'widget': self.toolbar,
            }
        }  # type: ActionsInfo

        genActions(self.actions)

        self.pchap_action = self.actions[
            'BookView.previousChapter']['action_ui']
        self.nchap_action = self.actions[
            'BookView.nextChapter']['action_ui']
        self.skip_action = self.actions[
            'BookView.skipLine']['action']

        self.toolbar.insertSeparator(
            self.actions['BookView.gotoCursorPosition']['action'])

    def _initModeline(self):
        # type: (BookView) -> None
        self.modeline = Modeline(self)
        self.modeline.setObjectName('book-modeline')
        self.modeline.update_(title="No book loaded")

    def updateModeline(self):
        # type: (BookView) -> None
        if self.book is None:
            return
        self.modeline.update_(
            title=self.book.title,
            path=self.book.path,
            cursor_pos=self.cursor_pos,
            line_pos=self.line_pos,
            chap_pos=self.chapter_pos,
            viewed_chap_pos=self.viewed_chapter_pos,
            chap_total=len(self.book.chapters) - 1,
            progress=int(self.progress) if self.progress is not None else 0,
        )

    def _initChapter(self, reset=True):
        # type: (BookView, bool) -> None
        if not self.chapter_pos:
            self.chapter_pos = 0
            # This is the position of the chapter on actual display, which may
            #  not be the same as the chapter the cursor is on
            self.viewed_chapter_pos = 0

        # We split the text of the chapter to lines, and for each line the
        #  user types correctly, the `cursor_pos' (character position in
        #  chapter) is added to `persistent_pos' and the console is cleared.
        # We use the `line_pos' to set what line needs to be typed
        #  at the moment; this corresponds to the index of the line
        #  in `tobetyped_list'.
        if not self.cursor_pos or reset:
            self.cursor_pos = 0
            self.persistent_pos = 0

        if not self.progress:
            self.progress = 0

        self.setCursor()

        self.tobetyped = self.book.chapters[self.chapter_pos]['plain'] if\
            self.book and len(self.book.chapters) else ''

        self._prepTobetypedList()

        self.line_pos = self.calcLinePos(self.cursor_pos)

        self._setLine(self.line_pos)

    def _prepTobetypedList(self):
        # type: (BookView) -> None
        self.tobetyped_list = splittext(self.tobetyped, self.sdict,
                                        True, True, '\r')

    def setCursor(self):  # type: ignore[override]
        # type: (BookView) -> None
        self._cursor = QTextCursor(self.display.document())
        self.updateCursorPosition()
        self.display.setCursor(self._cursor)

        self.setMistakeCursor()

    def setMistakeCursor(self):
        # type: (BookView) -> None
        if self.cursor_pos is None:
            return
        self.mistake_cursor = QTextCursor(self.display.document())
        self.mistake_cursor.setPosition(self.cursor_pos)

    def setCaseMistakeSpans(self, spans):
        # type: (BookView, list[tuple[int, int]]) -> None
        """Apply the minor-mistake format without changing typed progress."""
        cursor = QTextCursor(self.display.document())
        for position, source_format in self._case_mistake_formats.items():
            cursor.setPosition(position)
            cursor.setPosition(position + 1, QTextCursor.KeepAnchor)
            current_format = cursor.charFormat()
            for property_id in (QTextFormat.ForegroundBrush,
                                QTextFormat.BackgroundBrush):
                current_format.clearProperty(property_id)
                if source_format.hasProperty(property_id):
                    current_format.setProperty(
                        property_id, source_format.property(property_id))
            cursor.setCharFormat(current_format)
        self._case_mistake_formats = {}

        for start, end in spans:
            for position in range(start, end):
                cursor.setPosition(position)
                cursor.setPosition(position + 1, QTextCursor.KeepAnchor)
                self._case_mistake_formats[position] = QTextCharFormat(
                    cursor.charFormat())
                cursor.mergeCharFormat(self.case_mistake_format)

    def _reapplyCaseMistakeFormats(self):
        # type: (BookView) -> None
        """Restore case feedback after a chord-format refresh."""
        for position in self._case_mistake_formats:
            cursor = QTextCursor(self.display.document())
            cursor.setPosition(position)
            cursor.setPosition(position + 1, QTextCursor.KeepAnchor)
            cursor.mergeCharFormat(self.case_mistake_format)

    def updateChordOutcomes(self):
        # type: (BookView) -> None
        if self.persistent_pos is not None and self.cursor_pos is not None:
            self.chord_highlighting.updateCursor(
                self.persistent_pos, self.cursor_pos)

    def _recordChordOutcome(self, result):
        # type: (BookView, object) -> None
        self.chord_highlighting.record(result)

    def updateCursorPosition(self, to_pos=None):
        # type: (BookView, int | None) -> None
        if self.cursor_pos is None:
            return
        pos = to_pos or self.cursor_pos
        self._cursor.setPosition(pos)
        self.highlight(full=False)
        self.updateChordHints()

    def updateChordHints(self):
        # type: (BookView) -> None
        """Refresh the chord hint bar for the word about to be typed."""
        bar = getattr(self, 'chord_hint_bar', None)
        if bar is None:
            return
        line = getattr(self, 'current_line', None)
        if line is None or self.cursor_pos is None or \
           self.persistent_pos is None:
            bar.update_('', 0)
            return
        offset = max(0, self.cursor_pos - self.persistent_pos)
        bar.update_(str(line), offset)

    def _announceChordStatus(self, message, progression=False):
        # type: (BookView, str, bool) -> None
        win = getattr(self, '_main_win', None)
        if win is None:
            return
        if progression:
            win.showChordProgressStatus(message)
        else:
            win.showChordDetectionStatus(message)

    def _announceValidatedChordFeedback(self, result):
        # type: (BookView, object) -> None
        if not isinstance(result, ValidatedChord):
            return
        self._announceChordStatus('Chord detected: {}'.format(result.word))

    def isSuccessfulChordOutput(self, output, cursor_pos):
        # type: (BookView, str, int | None) -> bool
        """Validate a completed token against the loaded map and book cursor.

        The actual output must exactly equal the word at this cursor,
        including case. WORD_RE supplies the same boundaries used by hints.
        """
        if not isinstance(output, str) or cursor_pos is None or not isinstance(
                getattr(self, 'tobetyped', None), str):
            return False
        if self.drill_context is not None and \
           self.drill_context.direct_outputs.get(output) != output.lower():
            return False
        if self._active_chord_routes is not None:
            if output not in self._active_chord_routes:
                return False
        elif output.lower() not in self.chords:
            return False
        for match in WORD_RE.finditer(self.tobetyped):
            if match.start() == cursor_pos:
                return match.group() == output
            if match.start() > cursor_pos:
                break
        return False

    def _refreshChordExposure(self, chapter_text='', announce_new=False):
        # type: (BookView, str, bool) -> tuple[str, ...]
        """Apply the domain lesson selection without involving presentation."""
        if self.drill_context is not None:
            self.drill_context.sync_targets()
            self.chords = {key: self.loaded_chords[key]
                           for key in self.drill_context.targets
                           if key in self.loaded_chords}
            routes = build_chord_routes(self.chords)
            self._active_chord_routes = {
                word: tuple(route for route in options if route.modifier is None and
                            route.base_key == self.drill_context.direct_outputs.get(word))
                for word, options in routes.items()
                if word in self.drill_context.direct_outputs
            }
            self._active_chord_routes = {word: options for word, options in
                                         self._active_chord_routes.items() if options}
            self._active_teaching_keys = frozenset()
            self.chord_hint_bar.setChords(self.chords, self._active_chord_routes)
            self.updateChordHints()
            return ()
        previous_teaching = getattr(self, '_active_teaching_keys', frozenset())
        lesson = self.chord_exposure.select(
            self.loaded_chords, chapter_text,
            full_chord_list=not self.adaptive_chord_lessons,
            word_keys=self._route_lesson_keys)
        self.chords = {key: self.loaded_chords[key] for key in lesson.hint_keys}
        self._active_chord_routes = None
        if self._chord_routes is not None and self._route_lesson_keys is not None:
            active_keys = self.chords.keys()
            self._active_chord_routes = {
                word: self._chord_routes[word]
                for word, keys in self._route_lesson_keys.items()
                if not keys.isdisjoint(active_keys)
            }
        self._active_teaching_keys = frozenset(lesson.teaching_keys)
        uncovered = ()
        if announce_new:
            uncovered = tuple(sorted(set(lesson.teaching_keys) - set(previous_teaching)))
        bar = getattr(self, 'chord_hint_bar', None)
        if bar is not None:
            bar.setChords(self.chords, self._active_chord_routes)
            self.updateChordHints()
        return uncovered

    def _currentChapterText(self):
        # type: (BookView) -> str
        display = getattr(self, 'display', None)
        return display.document().toPlainText() if display is not None else ''

    def _recordChordProgress(self, result):
        # type: (BookView, object) -> None
        """Persist only validated lesson-target successes, then refresh."""
        if self._active_chord_routes is not None and \
                isinstance(result, ValidatedChord):
            # Timing cannot tell which route was used. Do not credit a
            # modifier-only output to one of its possible base chords.
            routes = self._active_chord_routes.get(result.word, ())
            if not any(route.modifier is None and route.base_key in self.chords
                       for route in routes):
                return
        snapshot = self.chord_progress.record(result)
        if snapshot is not None:
            message_parts = []
            if snapshot.successful_uses == MIN_SUCCESSFUL_USES_FOR_MASTERY:
                message_parts.append('Chord learned: {}'.format(
                    snapshot.dictionary_key))
            # Only crossing mastery can change lesson membership. Ordinary
            # successes should not rescan the chapter or rebuild its overlay.
            uncovered = ()
            if snapshot.successful_uses == MIN_SUCCESSFUL_USES_FOR_MASTERY:
                uncovered = self._refreshChordExposure(
                    self._currentChapterText(), announce_new=True)
            if uncovered:
                message_parts.append('New chord to learn: {}'.format(
                    uncovered[0]))
            if message_parts:
                self._announceChordStatus(
                    '. '.join(message_parts), progression=True)
            if snapshot.successful_uses == MIN_SUCCESSFUL_USES_FOR_MASTERY:
                self.applyChordHighlighting()

    def setChordProgress(self, progress):
        # type: (BookView, ChordMasteryProgress) -> None
        """Replace the storage-backed domain progress after a user-dir change."""
        self.chord_progress = progress
        self.chord_exposure = AdaptiveChordExposure(
            progress, self.adaptive_chord_lesson_limit)
        self._refreshChordExposure(self._currentChapterText())
        self.applyChordHighlighting()

    def setAdaptiveChordLessons(self, enabled):
        # type: (BookView, bool) -> None
        """Set the explicit full-dictionary opt-out mode."""
        enabled = bool(enabled)
        if enabled == self.adaptive_chord_lessons:
            return
        self.adaptive_chord_lessons = enabled
        self._refreshChordExposure(self._currentChapterText())
        self.applyChordHighlighting()

    def setAdaptiveChordLessonLimit(self, limit):
        # type: (BookView, int) -> None
        """Change how many unmastered chords can enter the lesson."""
        limit = max(0, int(limit))
        if limit == self.adaptive_chord_lesson_limit:
            return
        self.adaptive_chord_lesson_limit = limit
        self.chord_exposure = AdaptiveChordExposure(
            self.chord_progress, self.adaptive_chord_lesson_limit)
        self._refreshChordExposure(self._currentChapterText())
        self.applyChordHighlighting()

    def setLearnChordModifiers(self, enabled):
        # type: (BookView, bool) -> None
        enabled = bool(enabled)
        if enabled == self.learn_chord_modifiers:
            return
        self.learn_chord_modifiers = enabled
        self._rebuildChordRoutes()
        self._refreshChordExposure(self._currentChapterText())
        self.applyChordHighlighting()

    def showEvent(self, event):
        super().showEvent(event)
        # Observe direct alternatives as well as modifier routes, but only
        # while this book view is visible. Hidden views must not accumulate
        # application-wide event filters.
        if hasattr(self, 'chord_hint_bar'):
            QApplication.instance().installEventFilter(self)

    def hideEvent(self, event):
        bar = getattr(self, 'chord_hint_bar', None)
        if bar is not None:
            bar.setAltHeld(False)
        QApplication.instance().removeEventFilter(self)
        super().hideEvent(event)

    def eventFilter(self, watched, event):
        # type: (BookView, QObject, QEvent) -> bool
        kind = event.type()
        if kind not in (QEvent.Hide, QEvent.WindowDeactivate, QEvent.FocusOut,
                        QEvent.KeyPress, QEvent.KeyRelease, QEvent.ShortcutOverride):
            return False
        bar = getattr(self, 'chord_hint_bar', None)
        if bar is None:
            return False
        def is_within(widget, root):
            while isinstance(widget, QWidget):
                if widget is root:
                    return True
                widget = widget.parentWidget()
            return False
        in_console = is_within(watched, self._console)
        in_display = is_within(watched, self.display)
        if ((kind == QEvent.Hide and watched is self) or
                (kind == QEvent.WindowDeactivate and watched is self.window()) or
                (kind == QEvent.FocusOut and (in_console or in_display))):
            bar.setAltHeld(False)
        if not (self.isVisible() and (in_console or in_display) and
                isinstance(event, QKeyEvent)):
            return False
        key = event.key()
        if key == Qt.Key.Key_Alt and kind in (QEvent.KeyPress, QEvent.KeyRelease):
            if not event.isAutoRepeat():
                bar.setAltHeld(kind == QEvent.KeyPress and not (
                    event.modifiers() & Qt.KeyboardModifier.ControlModifier))
            return False
        selectors = {Qt.Key.Key_A: 1, Qt.Key.Key_T: 2,
                     Qt.Key.Key_2: 2, Qt.Key.Key_3: 3, Qt.Key.Key_4: 4}
        # On macOS Option can translate the Qt key to a composed character.
        # Native virtual key codes retain the physical ANSI number key.
        native_numbers = {19: Qt.Key.Key_2, 20: Qt.Key.Key_3, 21: Qt.Key.Key_4}
        if (_is_macos() and event.modifiers() & Qt.KeyboardModifier.AltModifier and
                event.nativeVirtualKey() in native_numbers):
            key = native_numbers[event.nativeVirtualKey()]
        if (key in selectors and bar._alt_held and
                not (event.modifiers() & (Qt.KeyboardModifier.ControlModifier |
                                           Qt.KeyboardModifier.MetaModifier))):
            if kind == QEvent.ShortcutOverride:
                event.accept()
                return True
            if kind in (QEvent.KeyPress, QEvent.KeyRelease):
                if not event.isAutoRepeat():
                    bar.setSelector(key, selectors[key], kind == QEvent.KeyPress)
                return True
        return False

    def _rebuildChordRoutes(self):
        # type: (BookView) -> None
        self._chord_routes = None
        self._route_lesson_keys = None
        if self.learn_chord_modifiers:
            self._chord_routes = build_chord_routes(self.loaded_chords)
            self._route_lesson_keys = {
                word: frozenset(route.base_key for route in routes)
                for word, routes in self._chord_routes.items()
            }

    def setChords(self, chords):
        # type: (BookView, dict[str, object]) -> None
        self.loaded_chords = chords or {}
        if self.drill_context is not None:
            self.drill_context._loaded_chords = None
        self._rebuildChordRoutes()
        self._refreshChordExposure(self._currentChapterText())
        self.applyChordHighlighting()

    def highlight(self, full=False):
        # type: (BookView, bool) -> None
        self.display.full_highlight = full
        self.display.update()

    def setSource(self, chapter):
        # type: (BookView, Chapter) -> None
        service = getattr(self._console, 'highlighting_service', None)
        if service is not None and service.book_view is self:
            service.resetDocument()
        self._case_mistake_formats = {}
        document = QTextDocument()
        document.setHtml(chapter['html'])

        for image in chapter['images']:
            pixmap = QPixmap()
            pixmap.loadFromData(image['raw'])
            document.addResource(QTextDocument.ImageResource,
                                 QUrl(image['link']), pixmap)

        self.display.setDocument(document)
        self.chord_highlighting = ChordHighlighting(document)
        self._refreshChordExposure(chapter.get('plain',
                                               document.toPlainText()))
        self.applyChordHighlighting()

    def applyChordHighlighting(self):
        # type: (BookView) -> None
        """Diff lesson/theme changes; retain all unaffected token formats."""
        routes = self._active_chord_routes
        keys = self.chords.keys() if routes is None else routes.keys()
        self.chord_highlighting.refresh(
            keys, self.c_chordable.fg(), self.c_not_chorded.fg(),
            exact=routes is not None)
        self._reapplyCaseMistakeFormats()

    def anchorClicked(self, link):
        # type: (BookView, QUrl) -> None
        if self.book is None:
            return
        f = link.fileName()
        if link.scheme() in ["http", "https"]:
            self._controller.openUrl(link)
        elif f in self.book.chapter_lookup:
            pos = self.book.chapter_lookup[f]
            self.setChapter(pos)
        else:
            logger.error("{} not found".format(f))

    def resetSessionStatistics(self):
        # type: (BookView) -> None
        """Reset independent presentation and mastery session statistics."""
        self.stats_dock.resetSession()
        self.chord_mastery.reset()

    def setBook(self, book, save_data=None):
        # type: (BookView, Book, SaveData | None) -> None
        self.book = book
        if save_data:
            for p, v in save_data.items():
                self.__dict__[p] = v  # type: ignore[misc]
            self.cursor_pos = self.persistent_pos
            reset = False
        else:
            self.chapter_pos = 0
            reset = True

        self.chapter_lens = [chapter['len'] for chapter in self.book.chapters]
        self.total_len = sum(self.chapter_lens)

        if not self.stats_dock.connected:
            self.stats_dock.connectConsole(self._controller.console)
        # Loading another book starts a new typing context; it must not leave
        # an earlier success label/timer or candidate alive in this view.
        self.resetSessionStatistics()

        if self.autosave is None:
            self.autosave = Autosave(self._console)
            self.autosave.save.connect(self.maybeSave)

        complete = book.progress == 100

        if self.chapter_pos is None:
            logger.error('setBook: self.chapter_pos is None')
        else:
            self.setChapter(self.chapter_pos, True, reset)

        if complete:
            self.markComplete()

    def setChapter(self, pos, move_cursor=False, reset=True,
                   automatic=False):
        # type: (BookView, int, bool, bool, bool) -> None
        if self.book is None or self.chapter_pos is None:
            logger.error(f'setChapter: Unexpected None. book: {self.book}, '
                         f'chapter_pos: {self.chapter_pos}')
            return

        if self.drill_context is not None and automatic and move_cursor:
            self.drill_context.sentence_completed()

        # Normalise negative indices
        pos = pos if pos >= 0 else len(self.book.chapters) + pos

        # Check pos is in range
        if 0 <= pos < len(self.book.chapters):
            self.setSource(self.book.chapters[pos])
        else:
            logger.error(f'setChapter: pos {pos} is out of range '
                         f'(num chapters: {len(self.book.chapters)})')
            return

        self.viewed_chapter_pos = pos
        if not automatic:
            if getattr(self, 'stats_dock', None) is not None:
                self.resetSessionStatistics()
        if move_cursor:
            self.chapter_pos = pos
            self._initChapter(reset)
            # Clearing emits Console.textChanged synchronously. Do it only
            # after the new chapter's line state is valid; otherwise the
            # highlighting service can try to advance the completed chapter
            # again and recurse indefinitely.
            self._controller.console.clear()
            if self.drill_context is not None and automatic:
                self.drill_context.chapter_ready()
            if isspaceorempty(self.tobetyped):
                logger.debug("Skipping empty chapter")
                self.setChapter(pos + 1, move_cursor, automatic=automatic)
            self.updateProgress()
        elif pos == self.chapter_pos:
            self.setCursor()
        elif pos < self.chapter_pos:
            self.highlight(full=True)
        self.updateModeline()
        self.display.updateFont()
        self.updateToolbarActions()

    def setChapterAction(self, pos=None, move=None):
        # type: (BookView, str | None | bool, str | None) -> None
        # If no argstr, Qt passes a boolean in the first argument
        if self.drill_context is not None or pos is None or type(pos) is bool:
            return
        m = True if move in ['move', 'm'] else False
        try:
            p = int(pos)
            self.setChapter(p, m)
        except (TypeError, ValueError):
            if pos in ['next', 'n']:
                self.nextChapter(m)
            elif pos in ['previous', 'prev', 'p']:
                self.previousChapter(m)

    def nextChapter(self, move_cursor=False, automatic=False):
        # type: (BookView, bool, bool) -> None
        if self.drill_context is not None and not automatic:
            return
        if self.book is None or self.chapter_pos is None:
            logger.error(f'nextChapter: Unexpected None. book: {self.book}, '
                         f'chapter_pos: {self.chapter_pos}')
            return
        pos = self.chapter_pos + 1 if move_cursor \
            else self.viewed_chapter_pos + 1
        if pos >= len(self.book.chapters):
            return
        self.setChapter(pos, move_cursor, automatic=automatic)

    def _keyboardModifiers(self):
        # type: (BookView) -> Qt.KeyboardModifiers | None
        modifiers = None
        instance = QApplication.instance()
        if isinstance(instance, QGuiApplication):
            modifiers = instance.keyboardModifiers()
        else:
            logger.error('gotoCursorPosition: QApplication.instance() is '
                         f'{type(instance)}, not QGuiApplication. This should '
                         'never happen.')
        return modifiers

    def previousChapter(self, move_cursor=False):
        # type: (BookView, bool) -> None
        if self.drill_context is not None:
            return
        if self.chapter_pos is None:
            logger.error('previousChapter: Unexpected None. chapter_pos: '
                         f'{self.chapter_pos}')
            return
        pos = self.chapter_pos - 1 if move_cursor \
            else self.viewed_chapter_pos - 1
        if pos < 0:
            return
        self.setChapter(pos, move_cursor)

    def nextChapterAction(self):
        # type: (BookView) -> None
        if platform_policy.has_shortcut_modifier(
                self._keyboardModifiers()):
            self.nextChapter(True)
        else:
            self.nextChapter(False)

    def previousChapterAction(self):
        # type: (BookView) -> None
        if platform_policy.has_shortcut_modifier(
                self._keyboardModifiers()):
            self.previousChapter(True)
        else:
            self.previousChapter(False)

    def fillCharsAction(self, n="1"):
        # type: (BookView, str) -> None
        h = self._console.highlighting_service
        if h:
            try:
                n = int(n)
            except ValueError:
                return
            h.fillChars(n)

    def calcLinePos(self, cursor_pos):
        # type: (BookView, int) -> int
        tally = line_pos = 0
        if (not self.tobetyped_list or
                not isinstance(self.tobetyped_list, list)):
            logger.error("Bad tobetyped_list; {}".format(self.tobetyped_list))
        for line in self.tobetyped_list:
            tally += len(line)
            if tally > cursor_pos:
                break
            line_pos += 1
            self.persistent_pos = tally
        return line_pos

    def _setLine(self, pos):
        # type: (BookView, int) -> None
        if self.tobetyped_list:
            if not 0 <= pos < len(self.tobetyped_list):
                return logger.warning("line_pos out of range")
            if self.rdict:
                self.current_line = ManifoldStr(
                    self.tobetyped_list[pos],
                    self.rdict)  # type: str | ManifoldStr
            else:
                self.current_line = self.tobetyped_list[pos]

            if isspaceorempty(self.current_line):
                logger.debug("Skipping empty line")
                cs = self._controller.console.command_service
                if cs is not None:
                    position = (self.book, self.chapter_pos, self.line_pos,
                                self.progress)
                    # Clearing removes wrong input, but its synchronous signal
                    # can itself advance this empty line (or several of them).
                    self._controller.console.clear()
                    if position == (self.book, self.chapter_pos, self.line_pos,
                                    self.progress):
                        cs.advanceLine()
            else:
                self.updateChordHints()
        else:
            logger.error("Bad tobetyped_list; {}".format(self.tobetyped_list))

    def advanceLine(self):
        # type: (BookView) -> None
        if self.drill_context is not None:
            return
        cs = self._controller.console.command_service
        if cs is not None:
            self._controller.console.clear()
            cs.advanceLine()

    def setSdict(self, sdict):
        # type: (BookView, SDict) -> None
        self.sdict = sdict
        if not self.book or self.cursor_pos is None:
            return
        self._prepTobetypedList()
        self.line_pos = self.calcLinePos(self.cursor_pos)
        self._setLine(self.line_pos)

    def setRdict(self, rdict):
        # type: (BookView, RDict) -> None
        self.rdict = rdict
        if not self.book or self.line_pos is None:
            return
        self._setLine(self.line_pos)

    def maybeSave(self):
        # type: (BookView) -> None
        if self.drill_context is not None:
            self.drill_context.checkpoint()
            return
        if self.book and self.book.dirty:
            if self.persistent_pos is None or self.chapter_pos is None or \
               self.progress is None:
                logger.error('maybeSave: Unexpected None in positioning '
                             f'variables. persistent_pos: '
                             '{self.persistent_pos}, '
                             f'chapter_pos: {self.chapter_pos}, progress: '
                             f'{self.progress}')
                return
            logger.debug(f"Saving progress in '{self.book.title}'")
            data = {'persistent_pos': self.persistent_pos,
                    'chapter_pos': self.chapter_pos,
                    'progress': self.progress}  # type: SaveData
            if self._library.save(self.book, data):  # type: ignore[arg-type]
                self.book.dirty = False
            else:               # Saving failed
                logger.info("Can't save. Deactivating autosave.")
                self.autosave.on = False

    def switchToShelves(self):
        # type: (BookView) -> None
        if self.drill_context is not None:
            self.drill_context.return_to_book()
            return
        cs = self._controller.console.command_service
        if cs is not None:
            cs.switch('shelves')

    def gotoCursorPosition(self, move=False):
        # type: (BookView, bool) -> None
        if self.drill_context is not None:
            return
        if self.chapter_pos is None:
            return
        if getattr(self, 'stats_dock', None) is not None:
            self.resetSessionStatistics()
        self._controller.console.clear()
        if move:
            self.setChapter(self.viewed_chapter_pos, True)
            self.updateProgress()
        else:
            if self.viewed_chapter_pos != self.chapter_pos:
                self.setChapter(self.chapter_pos)
            self.display.centreAroundCursor()

    def gotoCursorPositionAction(self):
        # type: (BookView) -> None
        if platform_policy.has_shortcut_modifier(
                self._keyboardModifiers()):
            self.gotoCursorPosition(True)
        else:
            self.gotoCursorPosition(False)

    def updateToolbarActions(self):
        # type: (BookView) -> None
        self.nchap_action.setDisabled(self.drill_context is not None)
        self.pchap_action.setDisabled(self.drill_context is not None)
        if not self.book or self.drill_context is not None:
            return
        if self.viewed_chapter_pos == len(self.book.chapters) - 1:
            self.nchap_action.setDisabled(True)
        if self.viewed_chapter_pos == 0:
            self.pchap_action.setDisabled(True)

    def updateProgress(self):
        # type: (BookView) -> None
        if not self.chapter_lens or not self.total_len or \
           self.persistent_pos is None or self.book is None:
            return

        typed = self.persistent_pos
        for chapter_len in self.chapter_lens[0:self.chapter_pos]:
            typed += chapter_len

        self.progress = (typed / self.total_len) * 100
        self.book.updateProgress(self.progress)
        self.book.dirty = True

    @property
    def font_size(self):
        # type: (BookView) -> int
        return self.display.font_size

    @font_size.setter
    def font_size(self, val):
        # type: (BookView, int) -> None
        self.display.font_size = val

    @property
    def font_family(self):
        # type: (BookView) -> str
        return self.display.font_family

    @font_family.setter
    def font_family(self, val):
        # type: (BookView, str) -> None
        self.display.font_family = val

    def onLastChapter(self):
        # type: (BookView) -> bool
        if self.book is None or not len(self.book.chapters):
            return True
        return self.chapter_pos == len(self.book.chapters)-1

    def markComplete(self):
        # type: (BookView) -> None
        if self.drill_context is not None:
            self.drill_context.sentence_completed()
            self.drill_context.finish()
        self.cursor_pos = self.persistent_pos = len(self.tobetyped)
        self.setCursor()
        self.progress = 100
        if self.book is not None:
            self.book.updateProgress(self.progress)
        else:
            logger.error('markComplete: self.book is None')
        self.updateModeline()


if TYPE_CHECKING:
    from qt import (  # noqa: F401
        QPaintEvent, QWheelEvent, QIcon, QAction, QObject)
    from retype.services.chord_modifiers import ChordRoutes  # noqa: F401
    from retype.ui import MainWin  # noqa: F401
    from retype.controllers import MainController  # noqa: F401
    from typing import Union, Callable, Dict, TypedDict, Never  # noqa: F401
    from retype.extras.metatypes import (  # noqa: F401
        SaveData, BookViewSettings, Chapter, SDict, RDict, Book, ActionsInfo)
    Shortcut = Union[QKeySequence, QKeySequence.StandardKey, str, int]
