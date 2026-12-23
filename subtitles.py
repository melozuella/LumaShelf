"""Bounded subtitle loading, seekable cue lookup and a transparent caption surface."""
import bisect
import hashlib
import html
import os
import re
import tempfile
from pathlib import Path

from PySide6.QtCore import Qt, QPointF
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QTextLayout, QTextOption, QTextCharFormat
from PySide6.QtWidgets import QWidget

MAX_BYTES = 16 * 1024 * 1024
TIMING = re.compile(r'(\d{1,3}:\d{2}(?::\d{2})?[,.]\d+)\s*-->\s*(\d{1,3}:\d{2}(?::\d{2})?[,.]\d+)')


def clean_caption(value):
    value = re.sub(r'<[^>]*>', '', str(value))
    value = re.sub(r'\{\\[^}]*\}', '', value)
    return html.unescape(value).replace('\x00', '').strip()[:4000]


def parse_bytes(raw):
    if len(raw) > MAX_BYTES:
        raise ValueError('Altyazı dosyası 16 MB sınırını aşıyor.')
    if raw.startswith((b'\xff\xfe', b'\xfe\xff')):
        content = raw.decode('utf-16')
    else:
        try:
            content = raw.decode('utf-8-sig')
        except UnicodeDecodeError:
            content = raw.decode('cp1254', errors='replace')
    content = content.replace('\r\n', '\n').replace('\r', '\n')
    result = []
    def stamp(value):
        seconds = 0.
        for part in value.replace(',', '.').split(':'):
            seconds = seconds * 60 + float(part)
        return seconds
    for block in re.split(r'\n[ \t]*\n', content):
        lines = block.strip().splitlines()
        for i, line in enumerate(lines):
            match = TIMING.match(line.strip())
            if match:
                start, end = stamp(match[1]), stamp(match[2])
                caption = clean_caption('\n'.join(lines[i + 1:]))
                if end > start and caption:
                    result.append((start, end, caption))
                break
    return sorted(result)


def read_subtitles(path):
    with Path(path).open('rb') as handle:
        raw = handle.read(MAX_BYTES + 1)
    return raw, parse_bytes(raw)


def parse_subtitles(path):
    return read_subtitles(path)[1]


def import_subtitles(path, state, episode_id):
    """Run on a worker. Keep a portable copy so the original can be moved later."""
    raw, items = read_subtitles(path)
    if not items:
        raise ValueError('Zaman kodu içeren altyazı bulunamadı. Önceki altyazı korundu.')
    folder = Path(state) / 'subtitles' / str(int(episode_id))
    folder.mkdir(parents=True, exist_ok=True)
    dest = folder / (hashlib.sha256(raw).hexdigest() + '.srt')
    if not dest.exists():
        descriptor, temporary = tempfile.mkstemp(dir=folder, suffix='.tmp')
        try:
            with os.fdopen(descriptor, 'wb') as handle:
                handle.write(raw)
            os.replace(temporary, dest)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)
    return {'items': items, 'path': dest.relative_to(state).as_posix(), 'name': Path(path).name}


class SubtitleTimeline:
    def __init__(self, items=()):
        self.items = sorted(items)
        self.starts = [item[0] for item in self.items]
        self.max_ends = []
        end = 0.
        for item in self.items:
            end = max(end, item[1])
            self.max_ends.append(end)

    def at(self, seconds):
        end = bisect.bisect_right(self.starts, seconds)
        start = bisect.bisect_right(self.max_ends, seconds, 0, end)
        # Handle overlapping speakers and exclusive end boundaries without blank flashes.
        active = dict.fromkeys(text for a, b, text in self.items[start:end] if a <= seconds < b)
        return '\n'.join(active)[:4000]


class CaptionSurface(QWidget):
    """No layout size hint, stylesheet background, or video-wide subtitle strip."""
    def __init__(self, parent):
        super().__init__(parent)
        self.value = ''
        self.layout_text = None
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WA_NoSystemBackground)
        self.setAccessibleName('Altyazı')
        self.hide()

    def text(self):
        return self.value

    def setText(self, value):
        value = clean_caption(value)
        if value == self.value:
            return
        self.value = value
        self.setAccessibleDescription(value)
        self.relayout()
        self.setVisible(bool(value))

    def relayout(self):
        font = QFont('Arial')
        font.setPixelSize(max(18, min(30, round(self.parentWidget().height() * .042))))
        font.setWeight(QFont.DemiBold)
        self.layout_text = QTextLayout(self.value.replace('\n', '\u2028'), font)
        option = QTextOption(Qt.AlignHCenter)
        option.setWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)
        self.layout_text.setTextOption(option)
        fmt = QTextCharFormat()
        fmt.setForeground(QColor('white'))
        fmt.setTextOutline(QPen(QColor(0, 0, 0, 235), 1.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        section = QTextLayout.FormatRange()
        section.start = 0
        section.length = len(self.value.replace('\n', '\u2028').encode('utf-16-le')) // 2
        section.format = fmt
        self.layout_text.setFormats([section])
        self.layout_text.beginLayout()
        y = 2.
        while True:
            line = self.layout_text.createLine()
            if not line.isValid():
                break
            line.setLineWidth(max(1, self.width() - 12))
            line.setPosition(QPointF(6, y))
            y += line.height() + 2
        self.layout_text.endLayout()
        self.text_height = y + 2
        # Paint the white glyph fill separately: Qt's outlined text can otherwise
        # cover thin letter interiors with the outline pen at smaller sizes.
        self.fill_text = QTextLayout(self.value.replace('\n', '\u2028'), font)
        self.fill_text.setTextOption(option)
        fill_format = QTextCharFormat()
        fill_format.setForeground(QColor('white'))
        fill_section = QTextLayout.FormatRange()
        fill_section.start = 0
        fill_section.length = section.length
        fill_section.format = fill_format
        self.fill_text.setFormats([fill_section])
        self.fill_text.beginLayout()
        y = 2.
        while True:
            line = self.fill_text.createLine()
            if not line.isValid():
                break
            line.setLineWidth(max(1, self.width() - 12))
            line.setPosition(QPointF(6, y))
            y += line.height() + 2
        self.fill_text.endLayout()
        self.update()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.relayout()

    def paintEvent(self, event):
        if not self.value or self.layout_text is None:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        origin = QPointF(0, max(0, self.height() - self.text_height))
        self.layout_text.draw(painter, origin)
        painter.setPen(QColor('white'))
        self.fill_text.draw(painter, origin)
