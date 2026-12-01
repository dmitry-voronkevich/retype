"""A semantic, aligned dual-row CharaChorder hint bar.

Each listed chord gets a small two-row table: the prominent word-order row is
followed immediately by the secondary physical device-order row.  The labels
are intentionally visible so the distinction does not depend on colour.
"""
from qt import QHBoxLayout, QLabel, Qt, QWidget

from retype.services.theme import theme, C, Theme
from retype.services.chord_modifiers import ChordRoute, ChordRoutes
from retype.services.chords import WORD_RE, escape_chord_text

# How many upcoming known-chord words to show at once.
MAX_HINTS = 4
ALTERNATIVES_HELP = ('Hold Alt (Option on Mac) to show alternative chords '
                     'for this word.')
ORDER_HELP = 'Chord hints show word order first and device order beneath it.'
ORDER_TOOLTIP = ('Chord hints: word order is the memorisation order; '
                 'device order is physical left to right.')


@theme('BookView.ChordHintBar', C(fg='#666', bg='#EAE5D2'))
@theme('BookView.ChordHintBar.WordOrder', C(fg='#4A4A4A'))
@theme('BookView.ChordHintBar.DeviceOrder', C(fg='#777777'))
@theme('BookView.ChordHintBar.Active', C(fg='#1a7f37'))
class ChordHintBar(QWidget):
    def __init__(self, chords=None, parent=None):
        # type: (ChordHintBar, dict[str, object] | None, QWidget | None) -> None
        super().__init__(parent)
        self.setObjectName('chord-hint-bar')
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.chords = chords or {}
        self.routes = None  # type: ChordRoutes | None
        self._line = ''
        self._offset = 0
        self._alt_held = False

        self.hints_label = QLabel(self)
        self.hints_label.setTextFormat(Qt.TextFormat.RichText)
        self.hints_label.setWordWrap(True)
        self.hints_label.setAccessibleName('Chord hints')
        self.hints_label.setAccessibleDescription(ORDER_HELP)
        self.hints_label.setToolTip(ORDER_TOOLTIP)

        self.alternatives_indicator = QLabel('Alternatives', self)
        self.alternatives_indicator.setObjectName('chord-alternatives')
        self.alternatives_indicator.setAccessibleName('Alternative chord routes')
        self.alternatives_indicator.setAccessibleDescription(ALTERNATIVES_HELP)
        self.alternatives_indicator.setToolTip(ALTERNATIVES_HELP)
        self.alternatives_indicator.hide()

        layout = QHBoxLayout(self)
        layout.setContentsMargins(6, 2, 6, 2)
        layout.addWidget(self.hints_label, 1)
        layout.addWidget(self.alternatives_indicator)

        (self.c_bar, self.c_word_order, self.c_device_order,
         self.c_active) = self._loadTheme()
        for color in (self.c_bar, self.c_word_order, self.c_device_order,
                      self.c_active):
            color.changed.connect(self.themeUpdate)
        self.setVisible(bool(self.chords))
        self.themeUpdate()

    def _loadTheme(self):
        # type: (ChordHintBar) -> tuple[C, C, C, C]
        return (Theme.get('BookView.ChordHintBar'),
                Theme.get('BookView.ChordHintBar.WordOrder'),
                Theme.get('BookView.ChordHintBar.DeviceOrder'),
                Theme.get('BookView.ChordHintBar.Active'))

    def themeUpdate(self):
        # type: (ChordHintBar) -> None
        qss = Theme.getQss('BookView.ChordHintBar').replace(
            'BookView.ChordHintBar', 'QWidget#chord-hint-bar, QLabel')
        self.setStyleSheet(qss)
        # Theme roles are rendered inline because Qt rich text does not resolve
        # application QSS selectors inside its document.
        self._refresh()

    def setChords(self, chords: dict[str, object],
                  routes: ChordRoutes | None = None) -> None:
        self.chords = chords or {}
        self.routes = routes
        if routes is None:
            self._alt_held = False
        self.setVisible(bool(self.chords))
        self._refresh()

    def setAltHeld(self, held):
        # type: (ChordHintBar, bool) -> None
        if self.routes is None or self._alt_held == held:
            return
        self._alt_held = held
        self._refresh()

    def _refresh(self):
        # type: (ChordHintBar) -> None
        current = ''
        current_routes = ()  # type: tuple[ChordRoute, ...]
        if self.routes:
            current = next((m.group() for m in WORD_RE.finditer(self._line)
                            if m.end() > self._offset), '')
            current_routes = self.routes.get(current, ())
        has_alternatives = len(current_routes) > 1
        self.alternatives_indicator.setVisible(has_alternatives)
        showing_alternatives = has_alternatives and self._alt_held
        hints = []  # type: list[tuple[str, object, bool]]
        if showing_alternatives:
            hints.extend((current, route, index == 0)
                         for index, route in enumerate(current_routes))
        elif self.chords:
            hints = self.upcomingHints(self._line, self._offset)
        self._render(hints, has_alternatives, showing_alternatives)

    def upcomingHints(self, line, offset):
        # type: (ChordHintBar, str, int) -> list[tuple[str, object, bool]]
        """Return ``(word, chord, is_active)`` for known upcoming words.

        ``offset`` is the number of characters already typed on ``line``. The
        first word whose end is past ``offset`` is the active one; later known
        words retain the existing preview ordering and maximum hint count.
        """
        hints = []  # type: list[tuple[str, object, bool]]
        first = True
        for m in WORD_RE.finditer(line):
            if m.end() <= offset:
                continue  # already fully typed
            if self.routes is None:
                chord = self.chords.get(m.group().lower())
            else:
                choices = self.routes.get(m.group(), ())
                chord = choices[0] if choices else None
            if not chord:
                continue
            hints.append((m.group(), chord, first))
            first = False
            if len(hints) >= MAX_HINTS:
                break
        return hints

    @staticmethod
    def _word_order(chord):
        # type: (object) -> str
        return str(getattr(chord, 'word_order', chord))

    @staticmethod
    def _device_order(chord):
        # type: (object) -> str | None
        value = getattr(chord, 'device_order', None)
        return str(value) if value is not None else None

    def _render(self, hints, has_alternatives, showing_alternatives):
        # type: (ChordHintBar, list[tuple[str, object, bool]], bool, bool) -> None
        if not hints:
            self.hints_label.clear()
            self.hints_label.setAccessibleDescription(ORDER_HELP)
            self.hints_label.setToolTip(ORDER_TOOLTIP)
            return

        word_color = escape_chord_text(self.c_word_order.fg().name())
        device_color = escape_chord_text(self.c_device_order.fg().name())
        active_color = escape_chord_text(self.c_active.fg().name())
        cells = []
        legend = {}
        accessible = [
            'Chord hints. Each hint has a word order row and, when layout data '
            'is available, a device order row.'
        ]

        if showing_alternatives:
            accessible.append('Showing all chord routes for the current word.')
        elif has_alternatives:
            accessible.append(ALTERNATIVES_HELP)

        for word, chord, is_active in hints:
            modifier = chord.modifier if isinstance(chord, ChordRoute) else None
            base = chord.chord if isinstance(chord, ChordRoute) else chord
            word_order = self._word_order(base)
            device_order = self._device_order(base)
            safe_word = escape_chord_text(word)
            visual_suffix = f' | {modifier.glyph}' if modifier else ''
            spoken_suffix = ''
            if modifier:
                full_name = f'{modifier.notation} ({modifier.description})'
                spoken_suffix = f' | {full_name}'
                legend[modifier] = (full_name if modifier.glyph == modifier.notation
                                    else f'{modifier.glyph} = {full_name}')
            safe_word_order = escape_chord_text(word_order + visual_suffix)
            top_style = (
                'color:{};'.format(active_color) if is_active else
                'color:{};'.format(word_color))
            top_text = '{} → {}'.format(safe_word, safe_word_order)
            if is_active:
                top_text = '<strong>{}</strong>'.format(top_text)
            rows = [
                '<tr><th scope="row" class="chord-word-order" '
                'style="color:{};">word order:&nbsp;</th><td '
                'class="chord-word-order" style="{}">{}</td></tr>'.format(
                    word_color, top_style, top_text),
            ]
            if device_order is not None:
                safe_device_order = escape_chord_text(device_order + visual_suffix)
                rows.append(
                    '<tr><th scope="row" class="chord-device-order" '
                    'style="color:{};">device order:&nbsp;</th><td '
                    'class="chord-device-order" style="color:{};">{}</td>'
                    '</tr>'.format(device_color, device_color,
                                   safe_device_order))
            description = f'{word}; word order: {word_order}{spoken_suffix}'
            if device_order is not None:
                description += f'; device order: {device_order}{spoken_suffix}'
            accessible.append(description)

            # The nested table keeps the physical row directly beneath its
            # corresponding word row. The outer table gives every hint an
            # aligned column while allowing Qt to wrap long chord strings.
            cells.append(
                '<td valign="top"><table class="chord-hint" '
                'role="group" cellspacing="0" cellpadding="0">{}</table>'
                '</td>'.format(''.join(rows)))

        table_rows = ''.join('<tr>{}</tr>'.format(''.join(cells[i:i + MAX_HINTS]))
                             for i in range(0, len(cells), MAX_HINTS))
        markup = (
            '<table class="chord-hints" role="presentation" width="100%" '
            'cellspacing="8" cellpadding="0">{}</table>'.format(table_rows))
        self.hints_label.setAccessibleDescription(' '.join(accessible))
        self.hints_label.setToolTip('\n'.join([ORDER_TOOLTIP, *legend.values()]))
        self.hints_label.setText(markup)

    def update_(self, line, offset):
        # type: (ChordHintBar, str, int) -> None
        self._line = str(line)
        self._offset = offset
        self._refresh()
