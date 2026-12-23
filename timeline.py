"""Click-to-seek input and asynchronous inspection of local media."""
import json
import math
import re
import subprocess
from collections import OrderedDict

from PySide6.QtCore import Qt, QThreadPool, QTimer, Signal
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import QFrame, QLabel, QSlider, QStyle, QStyleOptionSlider, QVBoxLayout

from library import FLAGS, media_bin
from widgets import Task, clock


def media_output(command, timeout):
    try:
        result = subprocess.run(command, capture_output=True, timeout=timeout, creationflags=FLAGS)
        return result.stdout if result.returncode == 0 else b''
    except (OSError, subprocess.TimeoutExpired):
        return b''


class SeekSlider(QSlider):
    seek_requested = Signal(int)
    preview_requested = Signal(int, int)
    preview_left = Signal()

    def __init__(self):
        super().__init__(Qt.Horizontal)
        self.setRange(0, 0)
        self.setStyleSheet('QSlider::groove:horizontal{height:4px;background:transparent;border:0;}'
                           'QSlider::sub-page:horizontal{background:#a9f52a;border:0;border-radius:2px;}'
                           'QSlider::add-page:horizontal{background:#777;border:0;border-radius:2px;}'
                           'QSlider::handle:horizontal{background:#ffffff;width:11px;margin:-4px 0;border-radius:5px;}')
        self.setMouseTracking(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(27)
        self.setAccessibleName('Video zaman çizgisi')
        self.setAccessibleDescription('Bir zamana tıklayarak atla. Kareyi görmek için üzerinde gez.')
        self.actionTriggered.connect(lambda _: self.seek_requested.emit(self.sliderPosition()))

    def time_at(self, x):
        option = QStyleOptionSlider()
        self.initStyleOption(option)
        style = self.style()
        groove = style.subControlRect(QStyle.CC_Slider, option, QStyle.SC_SliderGroove, self)
        handle = style.subControlRect(QStyle.CC_Slider, option, QStyle.SC_SliderHandle, self)
        span = max(1, groove.width() - handle.width())
        relative = max(0, min(span, round(x) - groove.x() - handle.width() // 2))
        return QStyle.sliderValueFromPosition(self.minimum(), self.maximum(), relative, span, option.upsideDown)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and self.maximum() > 0:
            self.setFocus(Qt.MouseFocusReason)
            self.seek_requested.emit(self.time_at(event.position().x()))
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self.maximum() > 0:
            x = round(event.position().x())
            self.preview_requested.emit(self.time_at(x), x)
        event.accept()

    def leaveEvent(self, event):
        self.preview_left.emit()
        super().leaveEvent(event)


class SeekPreview(QFrame):
    def __init__(self, parent):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setFixedWidth(184)
        self.setStyleSheet('QFrame{background:rgba(32,32,32,235);border:1px solid rgba(255,255,255,75);border-radius:12px;}'
                           'QLabel{background:transparent;border:0;color:#ecedf0;font-weight:700;}')
        layout = QVBoxLayout(self)
        layout.setContentsMargins(5, 5, 5, 4)
        layout.setSpacing(3)
        self.picture = QLabel()
        self.picture.setFixedSize(172, 97)
        self.picture.setAlignment(Qt.AlignCenter)
        self.time = QLabel()
        self.time.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.picture)
        layout.addWidget(self.time)
        self.hide()
        self.path = ''
        self.cache = OrderedDict()
        self.wanted = self.running = None
        self.generation = 0
        self.last_pointer = None
        self.debounce = QTimer(self, singleShot=True, interval=95)
        self.debounce.timeout.connect(self.start_request)
        self.binary = media_bin('ffmpeg')

    def set_source(self, path=''):
        self.dismiss()
        self.path = path
        self.cache.clear()
        self.generation += 1

    def dismiss(self):
        self.last_pointer = self.wanted = None
        self.debounce.stop()
        self.hide()

    def inspect(self, milliseconds, max_time, anchor):
        if not self.path:
            return
        self.last_pointer = anchor
        seconds = min(milliseconds // 1000, max(0, (max_time - 150) // 1000))
        # One frame per second keeps the preview responsive and the cache bounded.
        key = (self.path, seconds)
        self.time.setText(clock(milliseconds / 1000))
        if key != self.wanted:
            self.wanted = key
            self.picture.clear()
            self.picture.setVisible(False)
            if key in self.cache:
                self.cache.move_to_end(key)
                self.show_image(self.cache[key])
            elif self.binary:
                self.debounce.start()
        self.place()
        self.show()
        self.raise_()

    def place(self):
        if self.last_pointer is None:
            return
        self.adjustSize()
        x = min(self.parentWidget().width() - self.width() - 6, self.last_pointer.x() - self.width() // 2)
        self.move(max(6, x), max(0, self.last_pointer.y() - self.height() - 9))

    def start_request(self):
        if self.wanted is None or self.wanted in self.cache or self.running is not None:
            return
        key = self.running = self.wanted
        path, second = key
        generation = self.generation
        command = [
            self.binary, '-hide_banner', '-loglevel', 'error', '-nostdin', '-threads', '1', '-filter_threads', '1',
            '-ss', str(second), '-i', path, '-map', '0:v:0', '-frames:v', '1',
            '-vf', 'scale=344:194:force_original_aspect_ratio=decrease:force_divisible_by=2',
            '-pix_fmt', 'yuvj420p', '-c:v', 'mjpeg', '-f', 'image2pipe', 'pipe:1',
        ]
        task = Task(lambda: (generation, key, media_output(command, 4)))
        task.signals.done.connect(self.finished)
        QThreadPool.globalInstance().start(task)

    def finished(self, result):
        generation, key, output = result
        self.running = None
        if generation == self.generation:
            image = QImage.fromData(output) if output else QImage()
            self.cache[key] = image
            if len(self.cache) > 40:
                self.cache.popitem(last=False)
            if key == self.wanted:
                self.show_image(image)
                self.place()
        if self.wanted and self.wanted not in self.cache:
            self.debounce.start(25)

    def show_image(self, image):
        if not image.isNull():
            pixmap = QPixmap.fromImage(image)
            ratio = self.devicePixelRatioF()
            pixmap = pixmap.scaled(round(172 * ratio), round(97 * ratio), Qt.KeepAspectRatio, Qt.SmoothTransformation)
            pixmap.setDevicePixelRatio(ratio)
            self.picture.setPixmap(pixmap)
            self.picture.setVisible(True)


OPENING = re.compile(r'^(?:intro(?:duction)?|opening(?: credits| titles)?|op(?: \d+)?|jenerik|açılış(?: jeneriği)?)$', re.I)


def intro_chapter(output):
    try:
        chapters = json.loads(output).get('chapters', [])
        for chapter in chapters:
            title = next((text for key, text in chapter.get('tags', {}).items() if key.casefold() == 'title'), '')
            if OPENING.fullmatch(title.strip()):
                start, end = float(chapter['start_time']), float(chapter['end_time'])
                if math.isfinite(start) and math.isfinite(end) and 0 <= start < end:
                    return round(start * 1000), round(end * 1000)
    except (ValueError, KeyError, TypeError, AttributeError):
        pass
    return None
