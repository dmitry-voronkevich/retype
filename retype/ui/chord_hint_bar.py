"""Accessible chord previews and momentary, indexed route hints."""
from qt import QHBoxLayout, QLabel, Qt, QWidget

from retype.services.theme import theme, C, Theme
from retype.services.chord_modifiers import ChordModifier, ChordRoute, ChordRoutes
from retype.services.chords import WORD_RE, escape_chord_text

MAX_HINTS = 4
ORDER_HELP = 'Chord hints show word order first and device order beneath it.'
ALTERNATIVES_HELP = ('Alternatives: hold Alt (Option on Mac) or Alt+A for hint 1; '
                     'Alt+2 or Alt+T for hint 2; Alt+3 or Alt+4 for later hints. '
                     'Release to return.')
ACTIONS = {
    ChordModifier.PLURAL: ('R↓', 'right pinky down, plural / -s'),
    ChordModifier.PRESENT: ('L↓', 'left pinky down, present tense (-ing)'),
    ChordModifier.PAST: ('L←', 'left pinky left, past tense'),
    ChordModifier.COMPARATIVE: ('R→', 'right pinky right, comparative'),
    ChordModifier.CAPITALIZE: ('⇧ Shift', 'Shift, initial capital'),
}


def selector_help(index):
    if index == 1:
        return 'Alt or Alt+A'
    if index == 2:
        return 'Alt+2 or Alt+T'
    return f'Alt+{index}'


@theme('BookView.ChordHintBar', C(fg='#666', bg='#EAE5D2'))
@theme('BookView.ChordHintBar.WordOrder', C(fg='#4A4A4A'))
@theme('BookView.ChordHintBar.DeviceOrder', C(fg='#777777'))
@theme('BookView.ChordHintBar.Active', C(fg='#1a7f37'))
class ChordHintBar(QWidget):
    def __init__(self, chords=None, parent=None):
        super().__init__(parent)
        self.setObjectName('chord-hint-bar')
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.chords = chords or {}
        self.routes = None  # type: ChordRoutes | None
        self._line = ''
        self._offset = 0
        self._alt_held = False
        self._selectors = []
        self._columns = 1

        self.hints_label = QLabel(self)
        self.hints_label.setTextFormat(Qt.TextFormat.RichText)
        self.hints_label.setWordWrap(True)
        self.hints_label.setAccessibleName('Chord hints')
        layout = QHBoxLayout(self)
        layout.setContentsMargins(6, 2, 6, 2)
        layout.addWidget(self.hints_label, 1)
        (self.c_bar, self.c_word_order, self.c_device_order,
         self.c_active) = self._loadTheme()
        for color in (self.c_bar, self.c_word_order, self.c_device_order,
                      self.c_active):
            color.changed.connect(self.themeUpdate)
        self.setVisible(bool(self.chords))
        self.themeUpdate()

    def _loadTheme(self):
        return (Theme.get('BookView.ChordHintBar'),
                Theme.get('BookView.ChordHintBar.WordOrder'),
                Theme.get('BookView.ChordHintBar.DeviceOrder'),
                Theme.get('BookView.ChordHintBar.Active'))

    def themeUpdate(self):
        qss = Theme.getQss('BookView.ChordHintBar').replace(
            'BookView.ChordHintBar', 'QWidget#chord-hint-bar, QLabel')
        self.setStyleSheet(qss)
        self._columns = self._columnCount(self.width())
        self._refresh()

    def setChords(self, chords: dict[str, object],
                  routes: ChordRoutes | None = None) -> None:
        self.chords = chords or {}
        self.routes = routes
        self._alt_held = False
        self._selectors.clear()
        self.setVisible(bool(self.chords))
        self._refresh()

    def setAltHeld(self, held):
        if not self.chords:
            held = False
        if self._alt_held == held and (held or not self._selectors):
            return
        self._alt_held = held
        if not held:
            self._selectors.clear()
        self._refresh()

    def setSelector(self, key, index, held):
        """Track physical selector keys so releasing one restores the prior one."""
        if not self._alt_held:
            return False
        self._selectors = [(k, i) for k, i in self._selectors if k != key]
        if held:
            self._selectors.append((key, index))
        self._refresh()
        return True

    def _refresh(self):
        hints = self.upcomingHints(self._line, self._offset) if self.chords else []
        selected = self._selectors[-1][1] if self._selectors else 1
        selected_word = None
        if self._alt_held and selected <= len(hints):
            word = hints[selected - 1][0]
            choices = self._routes_for(word)
            if len(choices) > 1:
                selected_word = (selected, word)
                hints = [(word, route, i == 0) for i, route in enumerate(choices)]
        self._render(hints, selected_word, selected if self._alt_held else None)

    def _routes_for(self, word):
        if self.routes is not None:
            return self.routes.get(word, ())
        chord = self.chords.get(word.lower())
        if chord is None:
            return ()
        return tuple(ChordRoute(word.lower(), item) for item in
                     (chord, *getattr(chord, 'alternatives', ())))

    def _columnCount(self, available_width):
        # Preserve side-by-side previews where there is room without forcing
        # four cells into a narrow panel or an enlarged font.
        width = max(1, self.fontMetrics().horizontalAdvance(
            'word order: abcdef → a+b+c') + 32)
        return max(1, min(MAX_HINTS, (available_width - 12) // width))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        columns = self._columnCount(event.size().width())
        if columns != self._columns:
            self._columns = columns
            self._refresh()

    def upcomingHints(self, line, offset):
        """Return known upcoming words in visible order, including duplicates."""
        hints = []
        for m in WORD_RE.finditer(line):
            if m.end() <= offset:
                continue
            if self.routes is None:
                chord = self.chords.get(m.group().lower())
            else:
                choices = self.routes.get(m.group(), ())
                chord = choices[0] if choices else None
            if chord:
                hints.append((m.group(), chord, not hints))
                if len(hints) >= MAX_HINTS:
                    break
        return hints

    @staticmethod
    def _word_order(chord):
        return str(getattr(chord, 'word_order', chord))

    @staticmethod
    def _device_order(chord):
        value = getattr(chord, 'device_order', None)
        return str(value) if value is not None else None

    def _action(self, modifier):
        glyph, description = ACTIONS[modifier]
        return f'[{glyph}]', description

    def _render(self, hints, selected_word, selected):
        if not hints:
            self.hints_label.clear()
            self.hints_label.setAccessibleDescription(ORDER_HELP)
            self.hints_label.setToolTip(ORDER_HELP)
            return
        escape = escape_chord_text
        word_color = escape(self.c_word_order.fg().name())
        device_color = escape(self.c_device_order.fg().name())
        active_color = escape(self.c_active.fg().name())
        lines = []
        cells = []
        accessible = [ORDER_HELP]
        actions = {}
        has_markers = False
        if selected_word:
            index, word = selected_word
            heading = f'Routes for hint {index}: {word} (hold {selector_help(index)}; release to return)'
            lines.append(f'<p><b>{escape(heading)}</b></p>')
            accessible.append('Showing all chord routes. ' + heading)
            actions[f'▾{index}'] = f'hold {selector_help(index)} to show alternative routes'
        elif selected is not None:
            accessible.append(f'Hint {selected} has no alternative routes.')

        for index, (word, chord, active) in enumerate(hints, 1):
            modifier = chord.modifier if isinstance(chord, ChordRoute) else None
            base = chord.chord if isinstance(chord, ChordRoute) else chord
            word_order = self._word_order(base)
            device_order = self._device_order(base)
            suffix = ''
            spoken = ''
            if modifier:
                cap, spoken = self._action(modifier)
                suffix = ' | ' + escape(cap)
                actions[cap] = spoken
            if self.routes and not selected_word:
                for route in self.routes.get(word, ()):
                    route_modifier = (route.modifier
                                      if isinstance(route, ChordRoute) else None)
                    if route_modifier:
                        route_cap, route_spoken = self._action(route_modifier)
                        actions[route_cap] = route_spoken
            marker = ''
            description = f'Hint {index}, {word}; word order: {word_order}'
            if spoken:
                description += '; ' + spoken
            if device_order is not None:
                description += '; device order: ' + device_order
            if not selected_word and len(self._routes_for(word)) > 1:
                has_markers = True
                marker = f' ▾{index}'
                actions[marker.strip()] = (
                    f'hold {selector_help(index)} to show alternative routes')
                description += f'; alternatives available, hold {selector_help(index)}'
            accessible.append(description)
            color = active_color if active else word_color
            top = f'{escape(word)} → {escape(word_order)}{suffix}{escape(marker)}'
            if active:
                top = f'<b>{top}</b>'
            line = (f'<span class="chord-word-order" style="color:{word_color}">'
                    f'word order: </span><span style="color:{color}">{top}</span>')
            if device_order is not None:
                line += (f'<br/><span class="chord-device-order" style="color:{device_color}">'
                         f'device order: {escape(device_order)}{suffix}</span>')
            cells.append(f'<td valign="top"><p class="chord-hint" role="group">{line}</p></td>')
        rows = ''.join('<tr>' + ''.join(cells[i:i + self._columns]) + '</tr>'
                       for i in range(0, len(cells), self._columns))
        lines.append(f'<table width="100%" cellspacing="4" cellpadding="0">{rows}</table>')
        if actions:
            action_text = 'Actions: ' + ' · '.join(f'{cap} {text}' for cap, text in actions.items())
            lines.append(f'<p>{escape(action_text)}</p>')
            accessible.append(action_text)
        if has_markers or selected_word:
            lines.append(f'<p>{escape(ALTERNATIVES_HELP)}</p>')
            accessible.append(ALTERNATIVES_HELP)
        self.hints_label.setAccessibleDescription(' '.join(accessible))
        self.hints_label.setToolTip('\n'.join(accessible))
        self.hints_label.setText(''.join(lines))

    def update_(self, line, offset):
        line = str(line)
        def current(text, pos):
            return next(((m.start(), m.end()) for m in WORD_RE.finditer(text)
                         if m.end() > pos), None)
        if line != self._line or current(line, offset) != current(self._line, self._offset):
            self._alt_held = False
            self._selectors.clear()
        self._line = line
        self._offset = offset
        self._refresh()
