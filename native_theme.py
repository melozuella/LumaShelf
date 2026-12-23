"""Windows theme for the library, dialogs and surrounding application chrome."""
from PySide6.QtCore import QByteArray, QRectF, QSize, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QPushButton


LIME = '#a9f52a'

STYLE = """
QWidget { background: #000; color: #f5f5f5; font: 14px 'Manrope'; }
QLabel { background: transparent; }
QLabel#muted { color: #b5b5b5; font-size: 13px; }
QLabel#heading { font-size: 32px; font-weight: 800; }
QLabel#section { font-size: 22px; font-weight: 750; }
QLabel#brand { font-size: 22px; font-weight: 800; }
QWidget#sidebar { border-right: 1px solid #242424; }
QWidget#toolbar { background: #000; }
QLabel#location { color: #b5b5b5; font-size: 13px; font-weight: 750; }
QPushButton {
    border: 1px solid #393939; border-radius: 12px; padding: 8px 13px;
    min-height: 21px; background: #1a1a1a; color: #f5f5f5; font-weight: 650;
}
QPushButton:hover { background: #252525; border-color: #555; }
QPushButton:pressed { background: #282828; border-color: #636363; }
QPushButton:focus, QLineEdit:focus, QComboBox:focus, QTextEdit:focus, QSpinBox:focus { border: 1px solid #dedede; }
QPushButton:disabled { color: #858585; background: #141414; border-color: #252525; }
QPushButton#primary {
    background: qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #393939,stop:.45 #232323,stop:1 #202020);
    border: 1px solid #6a6a6a; color: #fff; font-weight: 750;
}
QPushButton#primary:hover { background: #3b3b3b; border-color: #888; }
QPushButton#nav, QPushButton#sidebarAction {
    background: transparent; border: 1px solid transparent; color: #c2c2c2; padding: 10px 11px; text-align: left;
}
QPushButton#nav:hover, QPushButton#sidebarAction:hover { background: #181818; color: #fff; }
QPushButton#nav:checked { background: #222; border: 1px solid #474747; color: #fff; }
QPushButton#nav:focus, QPushButton#sidebarAction:focus { border: 1px solid #b0b0b0; }
QPushButton#filter { color: #d8d8d8; border-radius: 16px; background: #101010; }
QPushButton#filter:checked { background: #3c3c3c; border-color: #686868; color: #fff; }
QPushButton#profile { border-radius: 19px; padding: 5px 11px; }
QPushButton#shelfArrow { padding: 0; min-height: 0; }
QLineEdit, QTextEdit, QPlainTextEdit, QComboBox, QSpinBox, QDoubleSpinBox {
    background: #151515; border: 1px solid #363636; border-radius: 9px; padding: 7px 10px;
    min-height: 21px; selection-background-color: #595959;
}
QLineEdit#search { border-radius: 17px; padding: 7px 12px; }
QComboBox QAbstractItemView { background: #222; selection-background-color: #454545; }
QListWidget, QTableWidget {
    background: #111; border: 1px solid #303030; border-radius: 12px;
    outline: 0; selection-background-color: #383838;
}
QListWidget::item { padding: 9px; }
QListWidget::item:selected { background: #353535; }
QHeaderView::section { background: #242424; color: #b5b5b5; border: 0; padding: 9px; }
QTableWidget::item { padding: 5px; }
QTabWidget::pane { border: 0; }
QTabBar::tab { background: #111; color: #bbb; padding: 12px; border-bottom: 2px solid #252525; }
QTabBar::tab:hover { color: #fff; }
QTabBar::tab:selected { border-color: #ededed; color: #fff; }
QScrollArea { border: 0; }
QScrollBar:vertical { background: #101010; width: 8px; }
QScrollBar::handle:vertical { background: #4a4a4a; border-radius: 4px; min-height: 28px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar:horizontal { background: #101010; height: 8px; }
QScrollBar::handle:horizontal { background: #4a4a4a; border-radius: 4px; min-width: 30px; }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0; }
QFrame#surface { background: #111; border: 1px solid #303030; border-radius: 16px; }
QFrame#surface QLabel { background: transparent; }
QProgressBar { background: #404040; border: 0; border-radius: 2px; padding: 0; min-height: 4px; max-height: 4px; }
QProgressBar::chunk { background: #a9f52a; margin: 0; border: 0; border-radius: 2px; }
QSlider { background: transparent; }
QSlider::groove:horizontal { height: 5px; background: #444; border-radius: 2px; }
QSlider::sub-page:horizontal { background: #ddd; border-radius: 2px; }
QSlider::handle:horizontal { background: #f5f5f5; width: 13px; margin: -4px 0; border-radius: 6px; }
QToolTip { background: #222; color: #fafafa; border: 1px solid #555; padding: 5px; }
QCheckBox { spacing: 9px; }
QSplitter::handle { background: #1e1e1e; }
QStatusBar { color: #b5b5b5; font-size: 12px; }
QMenu { background: #1c1c1c; border: 1px solid #424242; padding: 4px; }
QMenu::item { padding: 9px 18px; }
QMenu::item:selected { background: #383838; }
"""

_GLYPHS = {
    'home': 'M3 10 12 3l9 7v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2zM9 21v-7h6v7',
    'library': 'M4 5v15m5-13v13m5-15v15m4-12 3 11',
    'collections': 'm12 3 9 5-9 5-9-5zM3 12l9 5 9-5M3 16l9 5 9-5',
    'admin': 'M4 6h6m4 0h6M4 12h10m4 0h2M4 18h4m4 0h8M10 4v4m4 2v4m-6 2v4',
    'plus': 'M12 5v14M5 12h14',
    'edit': 'm4 16-1 5 5-1L20 8l-4-4zM14 6l4 4',
    'back': 'M19 12H5m7-7-7 7 7 7',
    'play': 'm8 5 12 7-12 7z',
}


def _icon_pixmap(path, color, size):
    data = QByteArray(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">'
                      f'<path fill="none" stroke="{color}" stroke-width="1.8" '
                      f'stroke-linecap="round" stroke-linejoin="round" d="{path}"/></svg>'.encode())
    renderer = QSvgRenderer(data)
    pixmap = QPixmap(size * 2, size * 2)
    pixmap.setDevicePixelRatio(2)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    renderer.render(painter, QRectF(0, 0, size, size))
    painter.end()
    return pixmap


def glyph_button(label, icon, callback, kind=None):
    button = QPushButton(label)
    button.setAccessibleName(label)
    button.setCursor(Qt.PointingHandCursor)
    if kind:
        button.setObjectName(kind)
    path = _GLYPHS[icon]
    normal = QIcon(_icon_pixmap(path, '#eeeeee', 18))
    active = QIcon(_icon_pixmap(path, LIME, 18))
    button.setIcon(normal)
    button.setIconSize(QSize(18, 18))
    button.pressed.connect(lambda: button.setIcon(active))
    button.released.connect(lambda: button.setIcon(normal))
    button.clicked.connect(callback)
    return button
