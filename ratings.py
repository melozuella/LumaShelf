"""Accessible half-star controls, shared with poster rendering."""
import math
from PySide6.QtCore import Qt,Signal,QRectF,QPointF
from PySide6.QtGui import QPainter,QPainterPath,QColor,QPen
from PySide6.QtWidgets import QWidget,QHBoxLayout,QDoubleSpinBox,QPushButton

def stars_path(rect):
    path=QPainterPath();cx,cy=rect.center().x(),rect.center().y();radius=min(rect.width(),rect.height())/2
    for i in range(10):
        angle=-math.pi/2+i*math.pi/5;r=radius if i%2==0 else radius*.44;x=cx+math.cos(angle)*r;y=cy+math.sin(angle)*r
        path.moveTo(x,y) if i==0 else path.lineTo(x,y)
    path.closeSubpath();return path

def draw_stars(p,rect,value,count=5):
    width=rect.width()/count
    for i in range(count):
        box=QRectF(rect.x()+i*width+2,rect.y()+2,width-4,rect.height()-4);path=stars_path(box);p.fillPath(path,QColor('#5a5a5a'));p.save();portion=max(0,min(1,float(value or 0)-i));p.setClipRect(QRectF(box.x(),box.y(),box.width()*portion,box.height()));p.fillPath(path,QColor('#eee'));p.restore()

def score_text(value):return ('Puan yok' if not value else f'{value:g} / 5').replace('.',',')

class Stars(QWidget):
    changed=Signal(float)
    def __init__(self,value=0,editable=True):
        super().__init__();self.value=float(value or 0);self.hover=None;self.editable=editable;self.setFixedSize(170,34);self.setMouseTracking(True);self.setFocusPolicy(Qt.StrongFocus if editable else Qt.NoFocus);self.setCursor(Qt.PointingHandCursor if editable else Qt.ArrowCursor);self.setAccessibleName('Beş üzerinden buçuklu yıldız puanı');self.setToolTip('Yıldızın sol yarısı: buçuk; sağ yarısı: tam puan. Ok tuşlarıyla da ayarlayabilirsin.')
    def setValue(self,value):self.value=float(value or 0);self.update();self.setAccessibleDescription(score_text(self.value))
    def paintEvent(self,e):
        p=QPainter(self);p.setRenderHint(QPainter.Antialiasing);draw_stars(p,QRectF(self.rect()),self.hover if self.hover is not None else self.value)
        if self.hasFocus():p.setPen(QPen(QColor('#ddd'),1));p.drawRoundedRect(self.rect().adjusted(1,1,-1,-1),5,5)
    def mouseMoveEvent(self,e):
        if self.editable:self.hover=max(.5,min(5,math.ceil(e.position().x()/self.width()*10)/2));self.update()
    def leaveEvent(self,e):self.hover=None;self.update()
    def mousePressEvent(self,e):
        if self.editable and e.button()==Qt.LeftButton:self.setValue(max(.5,min(5,math.ceil(e.position().x()/self.width()*10)/2)));self.changed.emit(self.value)
    def keyPressEvent(self,e):
        if not self.editable:return
        value=self.value
        if e.key() in (Qt.Key_Right,Qt.Key_Up):value=min(5,value+.5)
        elif e.key() in (Qt.Key_Left,Qt.Key_Down):value=max(0,value-.5)
        elif e.key() in (Qt.Key_Delete,Qt.Key_Home):value=0
        elif e.key()==Qt.Key_End:value=5
        else:return super().keyPressEvent(e)
        self.setValue(value);self.changed.emit(value)

class RatingControl(QWidget):
    changed=Signal(float)
    def __init__(self,value=0):
        super().__init__();row=QHBoxLayout(self);row.setContentsMargins(0,0,0,0);row.setSpacing(10);self.stars=Stars(value);row.addWidget(self.stars);self.number=QDoubleSpinBox();self.number.setRange(0,5);self.number.setSingleStep(.5);self.number.setDecimals(1);self.number.setSpecialValueText('Puan yok');self.number.setSuffix(' / 5');self.number.setValue(value or 0);self.number.setAccessibleName('Puan, beş üzerinden yarım adımlı');self.number.setFixedWidth(118);row.addWidget(self.number);clear=QPushButton('Temizle');clear.setCursor(Qt.PointingHandCursor);clear.clicked.connect(lambda:self.apply(0));row.addWidget(clear);row.addStretch();self.stars.changed.connect(self.apply);self.number.valueChanged.connect(self.apply)
    def setValue(self,value):
        self.stars.setValue(value);self.number.blockSignals(True);self.number.setValue(value or 0);self.number.blockSignals(False)
    def apply(self,value):
        value=max(0,min(5,round(float(value)*2)/2));self.setValue(value);self.changed.emit(value)
