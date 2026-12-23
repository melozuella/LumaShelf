from pathlib import Path
import sys
import math
from collections import OrderedDict
from ratings import draw_stars
from PySide6.QtCore import Qt,QObject,Signal,QRunnable,QRectF,QSize,QTimer,QEvent,QPointF,QMimeData
from PySide6.QtGui import QPainter,QColor,QFont,QPixmap,QLinearGradient,QPainterPath,QIcon,QDrag,QPen
from PySide6.QtWidgets import QApplication,QWidget,QLabel,QPushButton,QVBoxLayout,QHBoxLayout,QScrollArea,QFrame,QAbstractButton,QTabWidget,QSizePolicy

STYLE='''
QWidget{background:#0b0d13;color:#f5f4ff;font:14px 'Manrope';}
QLabel#muted{color:#b6b6c8;font-size:13px;} QLabel#heading{font-size:30px;font-weight:700;}
QLabel#section{font-size:21px;font-weight:650;} QLabel#brand{font-size:22px;font-weight:750;}
QPushButton{background:#202537;border:1px solid #363b50;border-radius:8px;padding:10px 17px;min-height:20px;}
QPushButton:hover{background:#30364c;} QPushButton:pressed{background:#3d435e;}
QPushButton:focus,QLineEdit:focus,QComboBox:focus,QTextEdit:focus,QSpinBox:focus{border:2px solid #ac94ff;}
QPushButton:disabled{color:#85869c;background:#191d29;} QPushButton#primary{background:#ac94ff;color:#141020;border:1px solid #ac94ff;font-weight:700;}
QPushButton#primary:hover{background:#c3b2ff;} QPushButton#nav{background:transparent;border:0;color:#b6b6c8;padding:9px 12px;}
QPushButton#nav:checked{color:#ffffff;border-bottom:2px solid #ac94ff;border-radius:0;}
QLineEdit,QTextEdit,QComboBox,QSpinBox{background:#171b28;border:1px solid #383d53;border-radius:7px;padding:9px;min-height:20px;selection-background-color:#5d498e;}
QComboBox QAbstractItemView{background:#202537;selection-background-color:#4b3b73;}
QListWidget,QTableWidget{background:#141823;border:1px solid #30354a;border-radius:8px;outline:0;selection-background-color:#3d335b;}
QListWidget::item{padding:12px 10px;}QListWidget::item:selected{background:#3d335b;}QHeaderView::section{background:#202537;color:#b6b6c8;border:0;padding:9px;}
QTableWidget::item{padding:5px;}QTabWidget::pane{border:0;}QTabBar::tab{background:#171b28;padding:12px;border-bottom:2px solid #171b28;}QTabBar::tab:selected{border-color:#ac94ff;color:#d6caff;}
QScrollArea{border:0;}QScrollBar:vertical{background:#0b0d13;width:9px;}QScrollBar::handle:vertical{background:#45445f;border-radius:4px;min-height:28px;}QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical{height:0;}
QScrollBar:horizontal{background:#0b0d13;height:8px;}QScrollBar::handle:horizontal{background:#45445f;border-radius:4px;min-width:30px;}QScrollBar::add-line:horizontal,QScrollBar::sub-line:horizontal{width:0;}
QFrame#surface{background:#141823;border:1px solid #2b3042;border-radius:12px;}QFrame#surface QLabel{background:transparent;}
QProgressBar{background:#303246;border:0;border-radius:2px;max-height:4px;}QProgressBar::chunk{background:#ac94ff;border-radius:2px;}
QSlider::groove:horizontal{height:5px;background:#3c3d50;border-radius:2px;}QSlider::sub-page:horizontal{background:#b39aff;border-radius:2px;}QSlider::handle:horizontal{background:#f5f4ff;width:13px;margin:-4px 0;border-radius:6px;}
QToolTip{background:#242638;color:#f5f4ff;border:1px solid #ac94ff;padding:5px;}QCheckBox{spacing:9px;}
QSplitter::handle{background:#202537;}QStatusBar{color:#b6b6c8;font-size:12px;}QMenu{background:#202537;}QMenu::item{padding:9px 18px;}QMenu::item:selected{background:#4b3b73;}
QPushButton#shelfArrow{padding:0;min-height:0;}
'''

INK_COLORS = {
    '#0b0d13':'#1d242a', '#f5f4ff':'#ecedf0', '#b6b6c8':'#b6c1c8',
    '#ac94ff':'#bbcbd3', '#b39aff':'#bbcbd3', '#b69bff':'#bbcbd3', '#c9b6ff':'#ccdae0',
    '#141020':'#263239', '#c3b2ff':'#ccdae0', '#c7b8ff':'#bbcbd3', '#d6caff':'#dae4e9',
    '#141823':'#222b32', '#171b28':'#242e35', '#202537':'#2a333a', '#191d29':'#232b32',
    '#30364c':'#34424b', '#3d435e':'#41505a', '#363b50':'#45525b', '#383d53':'#45525b',
    '#30354a':'#3a4852', '#2b3042':'#36454e', '#3d335b':'#374955', '#4b3b73':'#405666',
    '#5d498e':'#456071', '#45445f':'#52636d', '#303246':'#394952', '#3c3d50':'#43545e',
    '#242638':'#2a333a', '#85869c':'#8999a3', '#10131d':'#20282f', '#222133':'#2a363f',
    '#33284d':'#33444f', '#e1d5ff':'#dae4e9', '#77708e':'#8095a3', '#9b8fbd':'#a0b2be',
}

def ink_style(style):
    for original, ink in INK_COLORS.items():
        style = style.replace(original, ink)
    return style

STYLE = ink_style(STYLE)

def text(value,kind=None):
    w=QLabel(str(value));w.setTextFormat(Qt.PlainText);w.setWordWrap(True)
    if kind:w.setObjectName(kind)
    return w

def btn(value,fn,primary=False):
    w=QPushButton(value);w.setCursor(Qt.PointingHandCursor);w.clicked.connect(fn)
    if primary:w.setObjectName('primary')
    return w

def clear(layout):
    while layout.count():
        item=layout.takeAt(0)
        if item.widget():item.widget().hide();item.widget().deleteLater()
        elif item.layout():clear(item.layout())

def clock(seconds):
    seconds=max(0,int(seconds));return f'{seconds//3600}:{seconds%3600//60:02}:{seconds%60:02}' if seconds>=3600 else f'{seconds//60:02}:{seconds%60:02}'

_art_cache=OrderedDict()
_art_bytes=0
_art_limit=32*1024*1024

def cover(path,width,height,dpr=1.,expand=True):
    global _art_bytes
    try:stamp=Path(path).stat().st_mtime_ns if path else 0
    except OSError:stamp=0
    key=(str(path),stamp,width,height,dpr,expand)
    if key in _art_cache:
        _art_cache.move_to_end(key);return _art_cache[key][0]
    p=QPixmap(str(path)) if path else QPixmap()
    if p.isNull():return QPixmap()
    dpr=max(1.,float(dpr))
    p=p.scaled(max(1,math.ceil(width*dpr)),max(1,math.ceil(height*dpr)),Qt.KeepAspectRatioByExpanding if expand else Qt.KeepAspectRatio,Qt.SmoothTransformation)
    p.setDevicePixelRatio(dpr)
    cost=p.width()*p.height()*4
    if cost<=_art_limit:
        while _art_cache and _art_bytes+cost>_art_limit:
            _,(_,old_cost)=_art_cache.popitem(last=False);_art_bytes-=old_cost
        _art_cache[key]=(p,cost);_art_bytes+=cost
    return p

def draw_cover(painter,pix,width,height):
    size=pix.deviceIndependentSize()
    painter.drawPixmap(QPointF((width-size.width())/2,(height-size.height())/2),pix)


def draw_backdrop(painter,pix,width,height):
    """Keep the complete composition, anchored beside the left-hand copy."""
    if pix.isNull():return
    size=pix.deviceIndependentSize()
    left=width-size.width()
    top=(height-size.height())/2
    painter.setRenderHint(QPainter.SmoothPixmapTransform)
    painter.drawPixmap(QPointF(left,top),pix)
    if left>8:
        edge=min(size.width()*.28,width*.17)
        blend=QLinearGradient(left,0,left+edge,0)
        blend.setColorAt(0,QColor('#101010'))
        blend.setColorAt(1,QColor(16,16,16,0))
        painter.fillRect(QRectF(left,top,edge,size.height()),blend)


def shade_backdrop(painter,width,height):
    shade=QLinearGradient(0,0,width,0)
    for stop,alpha in ((0,246),(.16,232),(.34,184),(.64,52),(1,16)):
        shade.setColorAt(stop,QColor(13,13,13,alpha))
    painter.fillRect(QRectF(0,0,width,height),shade)
    bottom=QLinearGradient(0,height*.4,0,height)
    bottom.setColorAt(0,QColor(8,8,8,0));bottom.setColorAt(1,QColor(8,8,8,184))
    painter.fillRect(QRectF(0,0,width,height),bottom)

class TaskSignals(QObject):
    done=Signal(object);failed=Signal(str);progress=Signal(str)
class Task(QRunnable):
    def __init__(self,fn):super().__init__();self.fn=fn;self.signals=TaskSignals()
    def run(self):
        try:self.signals.done.emit(self.fn())
        except Exception as e:self.signals.failed.emit(str(e))

class Art(QWidget):
    def __init__(self,path='',parent=None):
        super().__init__(parent);self.path=path;self.art_key=None;self.logo=QPixmap(str(Path(getattr(sys,'_MEIPASS',Path(__file__).parent))/'assets'/'lumashelf-logo.png'))
    def paintEvent(self,e):
        p=QPainter(self);p.setRenderHint(QPainter.Antialiasing);p.fillRect(self.rect(),QColor('#101010'))
        key=(self.path,self.width(),self.height(),self.devicePixelRatioF())
        if key!=self.art_key:self.art_image=cover(*key,expand=False);self.art_key=key
        image=self.art_image
        if not image.isNull():draw_backdrop(p,image,self.width(),self.height())
        shade_backdrop(p,self.width(),self.height())
        if image.isNull() and not self.logo.isNull():
            mark=self.logo.scaled(144,144,Qt.KeepAspectRatio,Qt.SmoothTransformation);p.setOpacity(.15);p.drawPixmap(self.width()-mark.width()-52,24,mark);p.setOpacity(1.)

class Poster(QAbstractButton):
    movie_drop = Signal(int, int, bool)
    movie_step = Signal(int, int)
    _movie_mime = 'application/x-lumashelf-movie'

    def __init__(self,title,fn,landscape=False,*,wide_title=False):
        super().__init__();self.item=title;self.landscape=landscape;self.wide_title=wide_title
        self.setFixedSize(260,207) if wide_title else self.setFixedSize(286,204) if landscape else self.setFixedSize(178,324)
        self.setCursor(Qt.PointingHandCursor);self.clicked.connect(fn);self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName(title.get('series_name') or title.get('name','İçerik'))
        path=(title.get('backdrop') or title.get('poster') or title.get('thumb')) if wide_title else title.get('thumb') if landscape else title.get('poster') or title.get('thumb')
        self.path=path;self.pix_dpr=self.devicePixelRatioF()
        self.pix=QPixmap();self.pix_loaded=False;self.drag_origin=None;self.drop_after=None
    def enable_reorder(self, move, step):
        self.setAcceptDrops(True)
        self.movie_drop.connect(move)
        self.movie_step.connect(step)
        self.setToolTip('Sürükleyerek sırala. Klavyeyle Ctrl ve ok tuşlarını kullan.')
        self.setAccessibleDescription(self.toolTip())
    def keyPressEvent(self, event):
        if self.acceptDrops() and event.modifiers() & Qt.ControlModifier:
            directions = {Qt.Key_Left: -1, Qt.Key_Up: -1, Qt.Key_Right: 1, Qt.Key_Down: 1}
            if event.key() in directions:
                self.movie_step.emit(self.item['id'], directions[event.key()])
                event.accept()
                return
        super().keyPressEvent(event)
    def mousePressEvent(self, event):
        if self.acceptDrops() and event.button() == Qt.LeftButton:
            self.drag_origin = event.position().toPoint()
        super().mousePressEvent(event)
    def mouseMoveEvent(self, event):
        if (self.drag_origin is not None and event.buttons() & Qt.LeftButton and
                (event.position().toPoint() - self.drag_origin).manhattanLength() >= QApplication.startDragDistance()):
            self.drag_origin = None
            self.setDown(False)
            drag = QDrag(self)
            mime = QMimeData()
            mime.setData(self._movie_mime, str(self.item['id']).encode('ascii'))
            drag.setMimeData(mime)
            drag.exec(Qt.MoveAction)
            return
        super().mouseMoveEvent(event)
    def mouseReleaseEvent(self, event):
        self.drag_origin = None
        super().mouseReleaseEvent(event)
    def dragEnterEvent(self, event):
        if isinstance(event.source(), Poster) and event.source() != self and event.mimeData().hasFormat(self._movie_mime):
            event.acceptProposedAction()
    def dragMoveEvent(self, event):
        self.drop_after = event.position().x() >= self.width()/2
        self.update()
        event.acceptProposedAction()
    def dragLeaveEvent(self, event):
        self.drop_after = None
        self.update()
    def dropEvent(self, event):
        source = event.source()
        if isinstance(source, Poster) and source != self and event.mimeData().hasFormat(self._movie_mime):
            after = event.position().x() >= self.width()/2
            self.drop_after = None
            self.update()
            event.acceptProposedAction()
            self.movie_drop.emit(source.item['id'], self.item['id'], after)
    def paintEvent(self,e):
        p=QPainter(self);p.setRenderHint(QPainter.Antialiasing);p.setRenderHint(QPainter.SmoothPixmapTransform);h=146 if self.wide_title else 160 if self.landscape else 248;r=QRectF(0,0,self.width(),h)
        if not self.pix_loaded or self.pix_dpr!=self.devicePixelRatioF():
            self.pix_dpr=self.devicePixelRatioF();self.pix=cover(self.path,self.width(),h,self.pix_dpr);self.pix_loaded=True
        clip=QPainterPath();clip.addRoundedRect(r,9,9);p.setClipPath(clip)
        if not self.pix.isNull():draw_cover(p,self.pix,self.width(),h)
        else:
            p.fillRect(r,QColor('#2a333a'))
            p.setPen(QColor('#bbcbd3'));p.setFont(QFont('Manrope',38,QFont.Bold));p.drawText(r,Qt.AlignCenter,(self.item.get('name') or '?')[:1].upper())
        overlay=QLinearGradient(0,h*.45,0,h);overlay.setColorAt(0,QColor(0,0,0,0));overlay.setColorAt(1,QColor(0,0,0,165));p.fillRect(r,overlay)
        if self.landscape:
            duration=self.item.get('duration',0);pos=self.item.get('position',0)
            if duration>0:p.fillRect(QRectF(0,h-4,self.width()*min(1,pos/duration),4),QColor('#bbcbd3'))
        p.setClipping(False)
        if self.underMouse() or self.hasFocus():p.setPen(QColor('#bbcbd3'));p.drawRoundedRect(r.adjusted(1,1,-1,-1),9,9)
        if self.drop_after is not None:p.fillRect(self.width()-3 if self.drop_after else 0,0,3,h,QColor('#bbcbd3'))
        if self.acceptDrops():
            p.setBrush(QColor('#263239'));p.setPen(Qt.NoPen);p.drawRoundedRect(self.width()-35,8,27,26,5,5)
            p.setBrush(QColor('#bbcbd3'))
            for dx in (0,5):
                for dy in (0,5,10):p.drawEllipse(self.width()-25+dx,15+dy,2,2)
        title=self.item.get('series_name') or self.item.get('name','')
        p.setPen(QColor('#ecedf0'));p.setFont(QFont('Manrope',10,QFont.DemiBold));p.drawText(0,h+7,self.width(),23,Qt.AlignLeft,p.fontMetrics().elidedText(title,Qt.ElideRight,self.width()))
        detail=(clock(self.item.get('position',0)) if self.item.get('kind')=='movie' else f"S{self.item.get('season',1):02} B{self.item.get('number',1):02}  ·  {clock(self.item.get('position',0))}") if self.landscape else ('Koleksiyon' if self.item.get('kind')=='collection' else 'Dizi' if self.item.get('kind')=='series' else 'Film')+('  ·  '+self.item['year'] if self.item.get('year') else '')
        if self.wide_title:
            genre=(self.item.get('genres') or '').split(',')[0].strip()
            detail=' · '.join(str(part) for part in (self.item.get('year'),genre or ('Dizi' if self.item.get('kind')=='series' else 'Film')) if part)
        p.setPen(QColor('#b6c1c8'));p.setFont(QFont('Manrope',9));p.drawText(0,h+29,self.width(),20,Qt.AlignLeft,p.fontMetrics().elidedText(detail,Qt.ElideRight,self.width()))
        if not self.landscape and self.item.get('kind')!='collection':
            if not self.wide_title:draw_stars(p,QRectF(0,h+51,77,19),self.item.get('rating'))
    def enterEvent(self,e):self.update();super().enterEvent(e)
    def leaveEvent(self,e):self.update();super().leaveEvent(e)

class PosterScroll(QScrollArea):
    def navigation(self, parent):
        bar = self.horizontalScrollBar()
        previous = self._arrow(parent, 'Rafta sola kaydır', -1)
        following = self._arrow(parent, 'Rafta sağa kaydır', 1)

        def sync():
            overflowing = bar.maximum() > bar.minimum()
            for button, enabled in ((previous, bar.value() > bar.minimum()), (following, bar.value() < bar.maximum())):
                button.setVisible(overflowing)
                button.setEnabled(enabled)

        bar.rangeChanged.connect(sync)
        bar.valueChanged.connect(sync)
        sync()
        return previous, following

    def _arrow(self, parent, label, delta):
        button = btn('', lambda: self.move_shelf(delta))
        button.setParent(parent)
        icon = QIcon()
        for color, mode in (('#ecedf0', QIcon.Normal), ('#697983', QIcon.Disabled)):
            pixmap = QPixmap(40, 40)
            pixmap.setDevicePixelRatio(2)
            pixmap.fill(Qt.transparent)
            painter = QPainter(pixmap)
            painter.setRenderHint(QPainter.Antialiasing)
            painter.setPen(QPen(QColor(color), 1.75, Qt.SolidLine, Qt.RoundCap))
            painter.drawLine(9-delta*2, 5, 9+delta*3, 10)
            painter.drawLine(9+delta*3, 10, 9-delta*2, 15)
            painter.end()
            icon.addPixmap(pixmap, mode)
        button.setIcon(icon)
        button.setIconSize(QSize(20,20))
        button.setToolTip(label)
        button.setAccessibleName(label)
        button.setObjectName('shelfArrow')
        button.setFixedSize(37, 35)
        return button

    def move_shelf(self, delta):
        bar = self.horizontalScrollBar()
        layout = self.widget().layout()
        first = layout.itemAt(0)
        extent = first.widget() if first else None
        step = extent.width()+layout.spacing() if extent else 1
        bar.setValue(bar.value()+delta*max(step, (self.viewport().width()//step-1)*step))

    def wheelEvent(self,event):
        bar=self.horizontalScrollBar();pixel=event.pixelDelta();angle=event.angleDelta()
        delta=pixel.x() or pixel.y() or (angle.x() or angle.y())/120*100
        old=bar.value()
        if delta and bar.maximum()>0:bar.setValue(round(old-delta))
        if bar.value()!=old:event.accept()
        else:super().wheelEvent(event)

def row_scroll(widgets,height):
    area=PosterScroll();area.setWidgetResizable(True);area.setFixedHeight(height);area.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff);area.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
    body=QWidget();l=QHBoxLayout(body);l.setContentsMargins(0,0,0,0);l.setSpacing(18)
    for w in widgets:l.addWidget(w)
    l.addStretch();area.setWidget(body);return area


class ContentTabs(QTabWidget):
    """Size the outer scrolling page to the selected tab, never its longest sibling."""
    def __init__(self):
        super().__init__()
        self.pending=False
        self.fit_timer=QTimer(self);self.fit_timer.setSingleShot(True);self.fit_timer.timeout.connect(self.fit_page)
        self.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Fixed)
        self.currentChanged.connect(self.schedule_fit)
    def addTab(self,page,label):
        page.installEventFilter(self)
        result=super().addTab(page,label)
        self.schedule_fit()
        return result
    def schedule_fit(self,*args):
        if not self.pending:
            self.pending=True
            self.fit_timer.start(0)
    def fit_page(self):
        self.pending=False
        page=self.currentWidget()
        if page is None:return
        layout=page.layout()
        width=max(200,self.width()-4)
        height=layout.totalHeightForWidth(width) if layout.hasHeightForWidth() else layout.sizeHint().height()
        height=max(height,layout.minimumSize().height())+(0 if self.tabBar().isHidden() else self.tabBar().sizeHint().height())+6
        if self.height()!=height:self.setFixedHeight(height)
    def resizeEvent(self,event):
        super().resizeEvent(event)
        self.schedule_fit()
    def eventFilter(self,obj,event):
        if obj is self.currentWidget() and event.type()==QEvent.LayoutRequest:self.schedule_fit()
        return super().eventFilter(obj,event)
