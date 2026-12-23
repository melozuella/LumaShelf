"""Fixed-geometry hero carousel and reversible application-only night presentation."""
from pathlib import Path
from PySide6.QtCore import Qt,QTimer,QEvent,QVariantAnimation
from PySide6.QtGui import QPainter,QPixmap,QColor,QLinearGradient
from PySide6.QtWidgets import QApplication,QWidget,QVBoxLayout,QHBoxLayout,QDialog,QFormLayout,QComboBox,QSlider,QCheckBox,QSizePolicy,QFrame,QProgressBar
from widgets import Art,text,btn,STYLE,cover,draw_backdrop,shade_backdrop
from audiofx import MODES


def bounded_setting(lib,key,default=35):
    try:return max(0,min(100,int(lib.setting(key,str(default)))))
    except (ValueError,TypeError):return default


def apply_vision(window,enabled=None,warm=None,dim=None):
    enabled=window.lib.setting('nightview','0')=='1' if enabled is None else enabled
    warm=bounded_setting(window.lib,'vision_warmth') if warm is None else warm;dim=bounded_setting(window.lib,'vision_dim',25) if dim is None else dim
    # NightView is a video filter. Never repolish the entire application while
    # the decoder and a modal dialog are active on the GUI thread.
    if hasattr(window,'player'):
        window.player.video.vision=(warm/100,dim/100) if enabled else (0.,0.);window.player.video.update()
    return enabled


class HeroCarousel(Art):
    HEIGHT = 423

    def __init__(self,window,titles):
        super().__init__();self.window=window;self.items=list(titles);self.index=0;self.paused=window.lib.setting('banner_auto','1')!='1';self.reduced=window.lib.setting('reduced_motion','0')=='1';self.fade=1.;self.old_pix=QPixmap();self.current_pix=QPixmap();self.pix_size=None
        self.setFixedHeight(self.HEIGHT);self.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Fixed);self.setAccessibleName('Kütüphanenden öne çıkan yapımlar')
        self.animation=QVariantAnimation(self);self.animation.setDuration(550);self.animation.setStartValue(0.);self.animation.setEndValue(1.);self.animation.valueChanged.connect(self.fade_value)
        self.timer=QTimer(self);self.timer.setInterval(8500);self.timer.timeout.connect(self.advance)
        v=QVBoxLayout(self);v.setContentsMargins(34,20,34,32);v.setSpacing(10)
        controls=QHBoxLayout();self.rotation=btn('Geçişi durdur',self.toggle_rotation);self.rotation.setFixedWidth(165);controls.addWidget(self.rotation);controls.addStretch();self.previous=btn('‹',lambda:self.move(-1));self.previous.setAccessibleName('Önceki yapım');self.previous.setFixedWidth(48);self.next=btn('›',lambda:self.move(1));self.next.setAccessibleName('Sonraki yapım');self.next.setFixedWidth(48);controls.addWidget(self.previous);self.counter=text('','muted');self.counter.setFixedWidth(66);self.counter.setAlignment(Qt.AlignCenter);controls.addWidget(self.counter);controls.addWidget(self.next);v.addLayout(controls);v.addStretch()
        self.context=text('KÜTÜPHANENDEN', 'heroContext');self.context.setStyleSheet('font-size:12px;font-weight:750;color:#eeeeee;background:transparent;');v.addWidget(self.context)
        self.heading=text('');self.heading.setStyleSheet('font-size:43px;font-weight:800;color:#ffffff;background:transparent;');self.heading.setFixedHeight(116);self.heading.setMaximumWidth(640);self.heading.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Fixed);v.addWidget(self.heading)
        self.metadata=text('');self.metadata.setStyleSheet('color:#dddddd;font-size:13px;background:transparent;');v.addWidget(self.metadata)
        self.description=text('','muted');self.description.setStyleSheet('font-size:14px;background:transparent;color:#d8d8d8;');self.description.setFixedHeight(46);self.description.setMaximumWidth(490);v.addWidget(self.description)
        actions=QHBoxLayout();self.play=btn('Oynat',self.play_current,True);self.details=btn('Bölümler ve ayrıntılar',self.details_current);actions.addWidget(self.play);actions.addWidget(self.details);actions.addStretch();v.addLayout(actions)
        self.resume_panel = QFrame()
        self.resume_panel.setObjectName('heroResume')
        self.resume_panel.setStyleSheet('QFrame#heroResume{background:rgba(34,34,34,195);border:1px solid #626262;border-radius:13px;}')
        self.resume_panel.setFixedWidth(186)
        resume_layout = QVBoxLayout(self.resume_panel)
        resume_layout.setContentsMargins(11, 7, 11, 8)
        resume_layout.setSpacing(6)
        resume_row = QHBoxLayout()
        resume_row.addWidget(text('İzleme ilerlemesi', 'muted'))
        resume_row.addStretch()
        self.resume_percent = text('')
        resume_row.addWidget(self.resume_percent)
        resume_layout.addLayout(resume_row)
        self.resume_progress = QProgressBar()
        self.resume_progress.setTextVisible(False)
        self.resume_progress.setAccessibleName('İzleme ilerlemesi')
        resume_layout.addWidget(self.resume_progress)
        actions.addWidget(self.resume_panel)
        for child in self.findChildren(QWidget):child.installEventFilter(self)
        self.present(False);self.update_rotation()
    def fade_value(self,value):self.fade=float(value);self.update()
    def present(self,animate=True):
        self.animation.stop();self.old_pix=self.current_pix;item=self.items[self.index] if self.items else None;self.path=(item.get('backdrop') or item.get('poster') or '') if item else '';self.pix_size=None
        self.current_pix=cover(self.path,self.image_width(),self.height(),self.devicePixelRatioF(),expand=False);self.pix_size=(self.width(),self.height(),self.devicePixelRatioF())
        self.heading.setToolTip(item['name'] if item else '');self.fit_heading()
        resume=item.get('_resume') if item else None
        self.context.setText('İZLEMEYE DEVAM ET' if resume else 'KÜTÜPHANENDEN')
        duration = resume.get('duration') or 0 if resume else 0
        if duration > 0:
            percentage = round(min(1, max(0, (resume.get('position') or 0) / duration)) * 100)
            self.resume_progress.setValue(percentage)
            self.resume_percent.setText(f'%{percentage}')
        self.resume_panel.setVisible(duration > 0)
        meta=[str(item.get('year') or ''), 'Dizi' if item.get('kind')=='series' else 'Film', item.get('genres') or ''] if item else []
        if resume and item.get('kind')=='series':meta.insert(0,f"S{resume.get('season',1):02} · B{resume.get('number',1):02}")
        self.metadata.setText(' · '.join(part for part in meta if part))
        description=(item.get('description') or 'Bu yapımı keşfetmek için ayrıntıları aç.') if item else ''
        self.description.setText(description[:136]+('…' if len(description)>136 else ''))
        self.counter.setText(f'{self.index+1} / {len(self.items)}' if self.items else '');self.play.setText('Devam et' if resume else 'Oynat' if item else 'İçerik ekle');self.details.setText('Ayrıntılar' if item else 'Yönetimi aç')
        if animate and not self.reduced and not self.old_pix.isNull():self.animation.start()
        else:self.fade=1.;self.update()
    def paintEvent(self,event):
        size=(self.width(),self.height(),self.devicePixelRatioF())
        if self.pix_size!=size:
            self.current_pix=cover(self.path,self.image_width(),self.height(),self.devicePixelRatioF(),expand=False);self.pix_size=size;self.old_pix=QPixmap()
        p=QPainter(self);p.fillRect(self.rect(),QColor('#101010'))
        for pix,opacity in ((self.old_pix,1. if self.fade<1. else 0.),(self.current_pix,self.fade)):
            if opacity>0 and not pix.isNull():
                p.setOpacity(opacity);draw_backdrop(p,pix,self.width(),self.height())
        p.setOpacity(1.);shade_backdrop(p,self.width(),self.height())
    def image_width(self):
        return max(1,self.width())
    def fit_heading(self):
        name=self.heading.toolTip() or 'Bu gece ne izliyoruz?'
        self.heading.setText(name)
        self.heading.setMaximumWidth(min(640,max(260,round(self.width()*.60))))
    def resizeEvent(self,event):
        target=max(423,min(475,round(self.width()*.36)))
        if self.height()!=target:self.setFixedHeight(target)
        super().resizeEvent(event)
        self.fit_heading()
    def play_current(self):
        self.pause()
        if self.items:self.window.play_title(self.items[self.index]['id'])
        else:self.window.new_title()
    def details_current(self):
        self.pause()
        if self.items:self.window.open_title(self.items[self.index]['id'])
        else:self.window.show_admin()
    def update_rotation(self):
        enough=len(self.items)>1;self.previous.setEnabled(enough);self.next.setEnabled(enough);self.rotation.setEnabled(enough);self.rotation.setText('Geçişi başlat' if self.paused else 'Geçişi durdur')
        if enough and not self.paused and self.isVisible():self.timer.start()
        else:self.timer.stop()
    def pause(self):self.paused=True;self.update_rotation()
    def toggle_rotation(self):
        self.paused=not self.paused;self.window.lib.set_setting('banner_auto',int(not self.paused));self.update_rotation()
    def move(self,delta,automatic=False):
        if not self.items:return
        if not automatic:self.pause()
        self.index=(self.index+delta)%len(self.items);self.present()
    def advance(self):
        if self.isVisible() and not self.underMouse() and self.window.isActiveWindow():self.move(1,True)
    def eventFilter(self,obj,event):
        if event.type()==QEvent.FocusIn:self.pause()
        return super().eventFilter(obj,event)
    def hideEvent(self,event):self.timer.stop();self.animation.stop();super().hideEvent(event)
    def showEvent(self,event):super().showEvent(event);self.update_rotation()


class ExperienceDialog(QDialog):
    def __init__(self,window):
        super().__init__(window);self.window=window;self.setWindowTitle('NightView ve ses');self.setMinimumWidth(470);self.setMaximumWidth(620);v=QVBoxLayout(self);v.setSpacing(14);v.addWidget(text('İzleme deneyimin','section'));form=QFormLayout();form.setSpacing(12)
        self.mode=QComboBox()
        for label,value in MODES:self.mode.addItem(label,value)
        self.mode.setCurrentIndex(max(0,self.mode.findData(window.player.effects.mode)));form.addRow('Ses modu',self.mode);v.addLayout(form)
        self.audio_info=text('','muted');v.addWidget(self.audio_info);self.mode.currentIndexChanged.connect(self.change_audio)
        self.vision=QCheckBox('NightView · video gece filtresi');self.vision.setChecked(window.lib.setting('nightview','0')=='1');v.addWidget(self.vision)
        self.warmth=QSlider(Qt.Horizontal);self.warmth.setRange(0,100);self.warmth.setValue(bounded_setting(window.lib,'vision_warmth'));self.warmth.setAccessibleName('Video sıcaklığı')
        self.dim=QSlider(Qt.Horizontal);self.dim.setRange(0,100);self.dim.setValue(bounded_setting(window.lib,'vision_dim',25));self.dim.setAccessibleName('Video karartma yoğunluğu')
        f=QFormLayout();f.addRow('Sıcaklık',self.warmth);f.addRow('Karartma',self.dim);v.addLayout(f);v.addWidget(text('Filtre yalnızca videoya uygulanır; arayüz ve monitör parlaklığı değişmez. Sıcaklık ve karartmayı ortamına göre ayarla.','muted'))
        self.auto=QCheckBox('Banner otomatik geçişleri');self.auto.setChecked(window.lib.setting('banner_auto','1')=='1');self.reduce=QCheckBox('Hareketi azalt · yumuşak geçişleri kapat');self.reduce.setChecked(window.lib.setting('reduced_motion','0')=='1');v.addWidget(self.auto);v.addWidget(self.reduce)
        self.vision.toggled.connect(self.change_vision);self.warmth.valueChanged.connect(self.change_vision);self.dim.valueChanged.connect(self.change_vision);self.auto.toggled.connect(self.change_banner);self.reduce.toggled.connect(self.change_banner)
        self.vision_timer=QTimer(self);self.vision_timer.setSingleShot(True);self.vision_timer.setInterval(180);self.vision_timer.timeout.connect(self.save_vision);self.finished.connect(self.save_vision)
        self.warmth.setEnabled(self.vision.isChecked());self.dim.setEnabled(self.vision.isChecked())
        row=QHBoxLayout();row.addWidget(btn('Orijinale dön',self.restore));row.addStretch();row.addWidget(btn('Tamam',self.accept,True));v.addLayout(row);self.update_audio_info();window.player.effects.failed.connect(self.sync_audio_mode)
    def sync_audio_mode(self,*args):
        mode=self.window.player.effects.mode;self.mode.blockSignals(True);self.mode.setCurrentIndex(self.mode.findData(mode));self.mode.blockSignals(False);self.update_audio_info()
    def update_audio_info(self):
        self.audio_info.setText({'original':'Kaynağın orijinal sesi; tüm oynatma hızları desteklenir.','premium':'Konuşma bandını vurgular, sert zirveleri yumuşatır. 1× hızda çalışır.','night':'Ses farklarını sıkıştırır; ani zirveleri azaltır. 1× hızda çalışır.','8d':'Kulaklıkta 12 saniyelik sağ-sol hareket efekti. Gerçek surround değildir; 1× hızda çalışır.'}[self.window.player.effects.mode])
    def change_audio(self):
        mode=self.mode.currentData();self.window.player.effects.set_mode(mode);mode=self.window.player.effects.mode;self.window.lib.set_setting('audio_mode',mode);self.mode.blockSignals(True);self.mode.setCurrentIndex(self.mode.findData(mode));self.mode.blockSignals(False);self.update_audio_info()
    def change_vision(self,*args):
        enabled=self.vision.isChecked();self.warmth.setEnabled(enabled);self.dim.setEnabled(enabled)
        apply_vision(self.window,enabled,self.warmth.value(),self.dim.value());self.vision_timer.start()
    def save_vision(self,*args):
        self.vision_timer.stop();lib=self.window.lib
        if self.window.closing:return
        with lib.lock:
            lib.db.executemany('INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',[('nightview',str(int(self.vision.isChecked()))),('vision_warmth',str(self.warmth.value())),('vision_dim',str(self.dim.value()))]);lib.db.commit()
    def change_banner(self,*args):
        lib=self.window.lib;lib.set_setting('banner_auto',int(self.auto.isChecked()));lib.set_setting('reduced_motion',int(self.reduce.isChecked()))
        for hero in self.window.findChildren(HeroCarousel):hero.paused=not self.auto.isChecked();hero.reduced=self.reduce.isChecked();hero.animation.stop();hero.fade=1.;hero.update();hero.update_rotation()
    def restore(self):
        self.mode.setCurrentIndex(0);self.vision.setChecked(False);self.warmth.setValue(35);self.dim.setValue(25);self.change_audio();self.change_vision();self.save_vision()
