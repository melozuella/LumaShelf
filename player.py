import re,json,os,time,sys
from pathlib import Path
if os.environ.get('QT_QPA_PLATFORM')=='offscreen':
    os.environ.setdefault('QT_FFMPEG_DECODING_HW_DEVICE_TYPES',',')
    os.environ.setdefault('QT_DISABLE_HW_TEXTURES_CONVERSION','1')
from PySide6.QtCore import Qt,QUrl,QTimer,Signal,QEvent,QRectF,QSize,QObject,QPoint,QThreadPool,QByteArray
from PySide6.QtGui import QShortcut,QKeySequence,QPainter,QColor,QImage,QPixmap,QIcon
from PySide6.QtWidgets import QWidget,QVBoxLayout,QHBoxLayout,QLabel,QSlider,QComboBox,QCheckBox,QFileDialog,QScrollArea,QFrame,QApplication,QDialog,QFormLayout,QDoubleSpinBox,QDialogButtonBox,QGridLayout,QSizePolicy
from PySide6.QtMultimedia import QMediaPlayer,QAudioOutput,QMediaMetaData,QVideoSink,QVideoFrame
from PySide6.QtSvg import QSvgRenderer
from widgets import text,btn,clock,clear,Task
from library import media_bin
from timeline import SeekSlider,SeekPreview
from intro_detection import automatic_intro,saved_intro
from extras import EpisodeDiary
from audiofx import AudioEffects
from power import PlaybackPower
from subtitles import parse_subtitles, import_subtitles, SubtitleTimeline, CaptionSurface, clean_caption

ICONS=Path(getattr(sys,'_MEIPASS',Path(__file__).parent))/'assets'
def player_icon(name,color='#f5f5f5'):
    """Neutral transport artwork with a lime glyph only while pressed."""
    symbols={
        'settings':'<path d="M4 6h4m4 0h8M4 12h10m4 0h2M4 18h4m4 0h8"/><circle cx="10" cy="6" r="2"/><circle cx="16" cy="12" r="2"/><circle cx="10" cy="18" r="2"/>',
        'volume':'<path d="M11 5 6 9H3v6h3l5 4zM15 8c3 2 3 6 0 8M18 5c5 4 5 10 0 14"/>',
    }
    if name in symbols:
        svg=f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><g fill="none" stroke="{color}" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">{symbols[name]}</g></svg>'
    else:
        svg=re.sub(r'#[0-9a-fA-F]{3,8}\b',color,(ICONS/(name+'.svg')).read_text(encoding='utf-8'))
    pix=QPixmap(48,48);pix.fill(Qt.transparent);painter=QPainter(pix)
    QSvgRenderer(QByteArray(svg.encode())).render(painter);painter.end()
    return QIcon(pix)

def set_player_icon(button,name):
    button.setProperty('transportIcon',name);button.setIcon(player_icon(name,'#a9f52a' if button.isDown() else '#f5f5f5'))

def icon_button(name,label,fn,primary=False):
    button=btn('',fn,primary);set_player_icon(button,name)
    button.setIconSize(QSize(23,23))
    button.setFixedSize(42,42) if primary else button.setFixedSize(38,38)
    button.setToolTip(label);button.setAccessibleName(label)
    base='background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 rgba(255,255,255,58),stop:1 rgba(255,255,255,16));border:1px solid rgba(255,255,255,90);' if primary else 'background:transparent;border:1px solid transparent;'
    button.setStyleSheet('QPushButton{'+base+'border-radius:19px;padding:0;min-height:0;}'
                         'QPushButton:hover{background:rgba(255,255,255,32);}'
                         'QPushButton:pressed{background:rgba(255,255,255,48);}'
                         'QPushButton:focus{border:1px solid #eeeeee;}QPushButton:disabled{background:transparent;}')
    button.pressed.connect(lambda:button.setIcon(player_icon(button.property('transportIcon'),'#a9f52a')))
    button.released.connect(lambda:button.setIcon(player_icon(button.property('transportIcon'))))
    return button

class VideoSurface(QWidget):
    """Paint decoded frames directly so video and controls share one QWidget surface."""
    clicked=Signal();doubleClicked=Signal()
    def __init__(self):
        super().__init__();self.sink=QVideoSink(self);self.sink.videoFrameChanged.connect(self.accept_frame);self.image=QImage();self.frame_count=0;self.last_frame=0.;self.overlay=None;self.caption=None;self.preview=None;self.skip=None;self.playing=False;self.vision=(0.,0.)
        self.setMouseTracking(True);self.setAttribute(Qt.WA_OpaquePaintEvent);self.setFocusPolicy(Qt.StrongFocus);self.setAccessibleName('Video oynatıcı');self.timer=QTimer(self);self.timer.setSingleShot(True);self.timer.timeout.connect(self.hide_controls)
        self.pending_frame=None;self.frame_timer=QTimer(self);self.frame_timer.setSingleShot(True);self.frame_timer.timeout.connect(self.present_frame)
        self.full_title = text('')
        self.full_title.setParent(self)
        self.full_title.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.full_title.setStyleSheet('background:rgba(24,24,24,205);color:white;border:1px solid #666;border-radius:12px;padding:10px 16px;font-size:16px;font-weight:750;')
        self.show_full_title = False
        self.full_title.hide()
    def videoSink(self):return self.sink
    def accept_frame(self,frame):
        if not frame.isValid():return
        self.pending_frame=QVideoFrame(frame)
        if not self.frame_timer.isActive():self.frame_timer.start(max(0,round(16-(time.monotonic()-self.last_frame)*1000)))
    def present_frame(self):
        frame=self.pending_frame;self.pending_frame=None
        if frame is None:return
        image=frame.toImage()
        if not image.isNull():self.image=image;self.last_frame=time.monotonic();self.frame_count+=1;self.update()
    def reset_frame(self):
        self.frame_timer.stop();self.pending_frame=None;self.image=QImage();self.last_frame=0.;self.update()
    def paintEvent(self,e):
        p=QPainter(self);p.fillRect(self.rect(),QColor('#000000'))
        if not self.image.isNull():
            size=self.image.size().scaled(self.size(),Qt.KeepAspectRatio);rect=QRectF((self.width()-size.width())/2,(self.height()-size.height())/2,size.width(),size.height());p.setRenderHint(QPainter.SmoothPixmapTransform);p.drawImage(rect,self.image)
            warmth,dim=self.vision
            if warmth:p.fillRect(rect,QColor(255,157,56,int(95*warmth)))
            if dim:p.fillRect(rect,QColor(0,0,0,int(120*dim)))
    def arrange(self):
        show_title = bool(self.show_full_title and self.overlay and self.overlay.isVisible() and self.full_title.text())
        self.full_title.setVisible(show_title)
        if show_title:
            width = min(max(1, self.width() - 48), self.full_title.sizeHint().width())
            self.full_title.setGeometry(24, 22, width, max(self.full_title.sizeHint().height(), self.full_title.heightForWidth(width)))
            self.full_title.raise_()
        if self.overlay:
            inset=max(15,min(32,self.width()//40))
            height=self.overlay.sizeHint().height()
            self.overlay.setGeometry(inset,max(0,self.height()-height-23),max(1,self.width()-2*inset),height)
            self.overlay.raise_()
        if self.caption:
            bottom=self.overlay.height()+40 if self.overlay and self.overlay.isVisible() else 24
            width=max(1,round(self.width()*.84));height=max(100,round(self.height()*.32))
            self.caption.setGeometry((self.width()-width)//2,max(0,self.height()-bottom-height),width,height);self.caption.raise_()
        if self.skip and self.overlay:
            self.skip.move(self.overlay.geometry().right()-self.skip.width()+1,max(0,self.overlay.y()-self.skip.height()-12))
            self.skip.raise_()
        if self.preview:
            self.preview.place()
            self.preview.raise_()
    def resizeEvent(self,e):super().resizeEvent(e);self.arrange()
    def reveal(self):
        if self.overlay:self.overlay.show();self.arrange()
        self.setCursor(Qt.ArrowCursor)
        if self.playing:self.timer.start(1800)
    def hide_now(self):
        if self.overlay:
            self.timer.stop();self.setFocus(Qt.OtherFocusReason);self.overlay.hide();self.setCursor(Qt.BlankCursor)
            if self.preview:self.preview.dismiss()
            self.arrange()
    def hide_controls(self):
        if not self.overlay or not self.playing:return
        focused=QApplication.focusWidget()
        interactive=bool(focused and self.overlay.isAncestorOf(focused) and isinstance(focused,QComboBox))
        if self.overlay.underMouse() or (self.skip and self.skip.underMouse()) or interactive:self.timer.start(600);return
        self.hide_now()
    def mouseMoveEvent(self,e):self.reveal();super().mouseMoveEvent(e)
    def mousePressEvent(self,e):
        if e.button()==Qt.LeftButton:self.clicked.emit();self.reveal()
    def mouseDoubleClickEvent(self,e):
        if e.button()==Qt.LeftButton:self.doubleClicked.emit();self.reveal()
    def eventFilter(self,obj,event):
        if event.type() in (QEvent.MouseMove,QEvent.FocusIn):self.reveal()
        return super().eventFilter(obj,event)

class PlayerKeyFilter(QObject):
    def __init__(self,player):super().__init__(player);self.player=player
    def eventFilter(self,obj,event):
        if event.type()==QEvent.KeyPress and event.key()==Qt.Key_Alt and not event.isAutoRepeat():
            p=self.player
            if p.isVisible() and p.current and QApplication.activeModalWidget() is None:
                p.video.hide_now();return True
        return False


class Player(QWidget):
    def __init__(self,window):
        super().__init__();self.window=window;self.lib=window.lib;self.current=None;self.resume_at=0;self.loaded=False;self.subtitles=[];self.starts=[];self.external_path='';self.full=False;self.watch_run=None
        self.subtitle_mode='off';self.external_items=[];self.subtitle_record=None;self.subtitle_request=0;self.timeline=SubtitleTimeline()
        self.power=PlaybackPower()
        self.media=QMediaPlayer(self);self.audio=QAudioOutput(self);self.audio.setVolume(.8);self.media.setAudioOutput(self.audio);self.effects=AudioEffects(self.media,self.audio,self);self.effects.failed.connect(window.notice);self.effects.set_mode(self.lib.setting('audio_mode','original'))
        outer=QVBoxLayout(self);outer.setContentsMargins(0,0,0,0);outer.setSpacing(0);self.header=QWidget();top=QHBoxLayout(self.header);top.setContentsMargins(24,12,24,12);top.addWidget(btn('‹ Kütüphaneye dön',self.leave));self.title=text('');self.title.setWordWrap(True);self.title.setStyleSheet('font-size:24px;font-weight:750;');top.addWidget(self.title,1);outer.addWidget(self.header)
        self.scroll=QScrollArea();self.scroll.setWidgetResizable(True);self.body=QWidget();self.body_layout=QVBoxLayout(self.body);self.body_layout.setContentsMargins(24,0,24,24);self.body_layout.setSpacing(20);self.scroll.setWidget(self.body);outer.addWidget(self.scroll,1)
        self.video=VideoSurface();self.video.setMinimumHeight(480);self.media.setVideoSink(self.video.sink);self.video.clicked.connect(self.toggle);self.video.doubleClicked.connect(self.fullscreen);self.body_layout.addWidget(self.video)
        self.caption=CaptionSurface(self.video);self.video.caption=self.caption
        self.controls=QFrame(self.video);self.controls.setObjectName('videoControls');self.controls.setStyleSheet('QFrame#videoControls{background:qlineargradient(x1:0,y1:0,x2:0.7,y2:1,stop:0 rgba(75,75,75,184),stop:0.45 rgba(30,30,30,184),stop:1 rgba(43,43,43,202));border:1px solid rgba(255,255,255,66);border-top-color:rgba(255,255,255,108);border-radius:20px;} QFrame#videoControls QLabel{background:transparent;color:#eeeeee;} QFrame#videoControls QComboBox{background:rgba(255,255,255,20);border:1px solid rgba(255,255,255,45);border-radius:9px;min-height:28px;}');cv=QVBoxLayout(self.controls);cv.setContentsMargins(16,8,16,10);cv.setSpacing(4);self.video.overlay=self.controls
        self.seek=SeekSlider()
        self.seek.seek_requested.connect(self.seek_to)
        self.seek.preview_requested.connect(self.preview_seek)
        self.preview=SeekPreview(self.video);self.video.preview=self.preview
        self.seek.preview_left.connect(self.preview.dismiss);timeline_row=QHBoxLayout();timeline_row.setSpacing(9);self.elapsed=text('00:00');self.remaining=text('00:00');
        for label in (self.elapsed,self.remaining):label.setStyleSheet('font-size:11px;font-weight:650;color:#eeeeee;background:transparent;');label.setMinimumWidth(38)
        timeline_row.addWidget(self.elapsed);timeline_row.addWidget(self.seek,1);timeline_row.addWidget(self.remaining);cv.addLayout(timeline_row)
        self.intro_range=None
        self.intro_generation=0
        self.intro_skip=btn('İntroyu atla',self.skip_intro)
        self.intro_skip.setToolTip('Algılanan jeneriğin sonuna atla')
        self.intro_skip.setStyleSheet('QPushButton{background:rgba(38,38,38,205);color:#ffffff;border:1px solid rgba(255,255,255,90);border-radius:17px;padding:7px 16px;}QPushButton:hover{background:rgba(70,70,70,225);}QPushButton:focus{border-color:#ffffff;}')
        self.intro_skip.setParent(self.video);self.intro_skip.adjustSize();self.intro_skip.hide();self.video.skip=self.intro_skip
        self.intro_edit=btn('Intro aralığı…',self.edit_intro);self.intro_edit.hide()
        row=QHBoxLayout();row.setSpacing(8);self.prev=icon_button('previous','Önceki bölüm',lambda:self.neighbor(-1));row.addWidget(self.prev);self.rewind_button=icon_button('rewind-10','10 saniye geri',lambda:self.jump(-10));row.addWidget(self.rewind_button);self.play_button=icon_button('pause','Duraklat',self.toggle,True);row.addWidget(self.play_button);self.forward_button=icon_button('forward-10','10 saniye ileri',lambda:self.jump(10));row.addWidget(self.forward_button);self.next=icon_button('next','Sonraki bölüm',lambda:self.neighbor(1));row.addWidget(self.next);self.time=text('00:00 / 00:00','muted');self.time.setParent(self.controls);self.time.hide();row.addStretch();self.rate=QComboBox()
        for rate in (.5,.75,1.,1.25,1.5,1.75,2.):self.rate.addItem(f'{rate:g}×',rate)
        self.rate.setCurrentIndex(2);self.rate.setAccessibleName('Oynatma hızı');self.rate.currentIndexChanged.connect(lambda:self.media.setPlaybackRate(self.rate.currentData()))
        row.addWidget(icon_button('volume','Sesi kapat / aç',lambda:self.audio.setMuted(not self.audio.isMuted())));self.volume=QSlider(Qt.Horizontal);self.volume.setRange(0,100);self.volume.setValue(80);self.volume.setFixedWidth(86);self.volume.setAccessibleName('Ses seviyesi');self.volume.valueChanged.connect(lambda v:self.audio.setVolume(v/100));self.volume.setStyleSheet('QSlider::groove:horizontal{height:4px;background:rgba(255,255,255,65);border-radius:2px;}QSlider::sub-page:horizontal{background:#eeeeee;border-radius:2px;}QSlider::handle:horizontal{background:#ffffff;width:10px;margin:-3px 0;border-radius:5px;}');row.addWidget(self.volume);self.settings_button=icon_button('settings','Oynatma ayarları',self.toggle_settings);row.addWidget(self.settings_button);row.addWidget(icon_button('fullscreen','Tam ekran',self.fullscreen));cv.addLayout(row)
        self.track_panel=QWidget();self.track_panel.setObjectName('playerTrackPanel');self.track_panel.setStyleSheet('QWidget#playerTrackPanel{background:transparent;}')
        settings_layout=QVBoxLayout(self.track_panel);settings_layout.setContentsMargins(0,8,0,2);settings_layout.setSpacing(8)
        tracks=QHBoxLayout();tracks.addWidget(text('Hız','muted'));tracks.addWidget(self.rate);tracks.addWidget(text('Ses','muted'))
        self.audio_tracks=QComboBox();self.audio_tracks.setMinimumWidth(85);self.audio_tracks.setMaximumWidth(130);self.audio_tracks.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon);self.audio_tracks.setMinimumContentsLength(6);self.audio_tracks.currentIndexChanged.connect(self.set_audio);tracks.addWidget(self.audio_tracks)
        tracks.addWidget(text('Altyazı','muted'));self.subtitle_tracks=QComboBox();self.subtitle_tracks.setMinimumWidth(105);self.subtitle_tracks.setMaximumWidth(170);self.subtitle_tracks.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon);self.subtitle_tracks.setMinimumContentsLength(8);self.subtitle_tracks.currentIndexChanged.connect(self.set_subtitle);tracks.addWidget(self.subtitle_tracks);tracks.addStretch();settings_layout.addLayout(tracks)
        actions=QHBoxLayout();self.subtitle_add=btn('SRT / VTT ekle',self.external_subtitles);actions.addWidget(self.subtitle_add);actions.addWidget(self.intro_edit);actions.addStretch();self.experience_button=btn('NightView / Ses',window.show_experience);self.experience_button.setAccessibleName('NightView gece filtresi ve ses modları');actions.addWidget(self.experience_button);settings_layout.addLayout(actions);cv.addWidget(self.track_panel);self.track_panel.hide()
        for child in [self.controls,*self.controls.findChildren(QWidget)]:child.setMouseTracking(True);child.installEventFilter(self.video)
        self.intro_skip.setMouseTracking(True);self.intro_skip.installEventFilter(self.video)
        self.error=text('');self.error.setStyleSheet('color:#ffb8cc');self.error.hide();self.body_layout.addWidget(self.error)
        self.next_episode_button=btn('Sıradaki bölümü oynat',lambda:self.neighbor(1),True)
        self.next_episode_button.hide()
        self.body_layout.addWidget(self.next_episode_button,0,Qt.AlignRight)
        self.diary=EpisodeDiary(self);self.body_layout.addWidget(self.diary)
        self.compact_episodes=False
        self.episodes_panel=QFrame();self.episodes_panel.setObjectName('playerEpisodes');self.episodes_panel.setStyleSheet('QFrame#playerEpisodes{background:#111111;border:1px solid rgba(255,255,255,32);border-radius:20px;}')
        self.episodes_layout=QVBoxLayout(self.episodes_panel);self.episodes_layout.setContentsMargins(14,14,14,14);self.episodes_layout.setSpacing(10)
        head=QHBoxLayout();head.addWidget(text('Bölümler','section'));head.addStretch();self.seasons=QComboBox();self.seasons.currentIndexChanged.connect(self.render_episodes);head.addWidget(self.seasons);self.episodes_layout.addLayout(head)
        self.mark_season_button=btn('Sezonu izledim',self.mark_selected_season);self.episodes_layout.addWidget(self.mark_season_button)
        self.auto=QCheckBox('Sonraki bölümü otomatik oynat');self.auto.setChecked(self.lib.setting('autoplay','1')=='1');self.auto.toggled.connect(lambda v:self.lib.set_setting('autoplay',int(v)));self.episodes_layout.addWidget(self.auto)
        self.list_body=QWidget();self.list_body.setStyleSheet('background:transparent;');self.list_layout=QVBoxLayout(self.list_body);self.list_layout.setContentsMargins(0,0,0,0);self.list_layout.setSpacing(7);self.list_layout.setAlignment(Qt.AlignTop)
        self.episode_scroll=QScrollArea();self.episode_scroll.setWidgetResizable(True);self.episode_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff);self.episode_scroll.setWidget(self.list_body);self.episode_scroll.setStyleSheet('QScrollArea{background:transparent;border:0;}');self.episodes_layout.addWidget(self.episode_scroll,1)
        # One grid keeps the diary under the canvas while the episodes align at its side.
        for widget in (self.video,self.error,self.next_episode_button,self.diary):self.body_layout.removeWidget(widget)
        self.stage_host=QWidget();self.stage_grid=QGridLayout(self.stage_host);self.stage_grid.setContentsMargins(0,0,0,0);self.stage_grid.setHorizontalSpacing(18);self.stage_grid.setVerticalSpacing(18);self.stage_grid.setColumnStretch(0,1)
        self.stage_grid.addWidget(self.video,0,0);self.stage_grid.addWidget(self.diary,1,0);self.stage_grid.addWidget(self.next_episode_button,2,0,Qt.AlignRight);self.stage_grid.addWidget(self.error,3,0);self.stage_grid.addWidget(self.episodes_panel,4,0);self.body_layout.insertWidget(0,self.stage_host)
        self.media.positionChanged.connect(self.position);self.media.durationChanged.connect(self.duration);self.media.mediaStatusChanged.connect(self.media_status);self.media.playbackStateChanged.connect(self.play_state);self.media.tracksChanged.connect(self.tracks);self.media.errorOccurred.connect(self.on_error);self.video.sink.subtitleTextChanged.connect(self.internal_subtitle)
        self.subtitle_timer=QTimer(self);self.subtitle_timer.setInterval(40);self.subtitle_timer.timeout.connect(self.update_subtitle)
        self.save_timer=QTimer(self);self.save_timer.setInterval(3000);self.save_timer.timeout.connect(self.save);self.save_timer.start();self.shortcuts=[]
        self.key_filter=PlayerKeyFilter(self);QApplication.instance().installEventFilter(self.key_filter)
        for key,fn in [('Space',self.toggle),('Left',lambda:self.jump(-10)),('Right',lambda:self.jump(10)),('F',self.fullscreen),('Escape',self.escape),('Ctrl+Right',lambda:self.neighbor(1)),('Ctrl+Left',lambda:self.neighbor(-1))]:
            shortcut=QShortcut(QKeySequence(key),self);shortcut.setContext(Qt.WidgetWithChildrenShortcut);shortcut.activated.connect(fn);self.shortcuts.append(shortcut)
    def toggle_settings(self):
        self.track_panel.setVisible(not self.track_panel.isVisible());self.controls.adjustSize();self.video.reveal()
    def resizeEvent(self,e):super().resizeEvent(e);QTimer.singleShot(0,self.fit_surface)
    def fit_surface(self):
        compact=bool(not self.full and self.current and self.current.get('kind')=='series' and self.scroll.viewport().width()>=1000)
        if compact!=self.compact_episodes:
            self.compact_episodes=compact;self.stage_grid.removeWidget(self.episodes_panel)
            self.stage_grid.addWidget(self.episodes_panel,0 if compact else 4,1 if compact else 0)
            self.episodes_panel.setMinimumWidth(300 if compact else 0);self.episodes_panel.setMaximumWidth(300 if compact else 16777215)
            self.episode_scroll.setMinimumHeight(0 if compact else 260)
            self.stage_grid.activate();self.render_episodes()
        if self.full:self.video.setFixedHeight(max(300,self.scroll.viewport().height()))
        else:self.video.setFixedHeight(max(320,min(620,int(self.video.width()*9/16),int(max(420,self.scroll.viewport().height())*.74))))
        self.episodes_panel.setMinimumHeight(self.video.height() if compact else 0);self.episodes_panel.setMaximumHeight(self.video.height() if compact else 16777215)
        self.video.arrange()
    def open(self,id,restart=False,start_at=None):
        if start_at is not None and self.current and self.current['id']==id and self.loaded:
            self.media.setPosition(max(0,int(start_at*1000)));self.window.show_player();return
        self.save();episode=self.lib.episode(id)
        if not episode or not Path(episode['path']).is_file():self.window.notice('Video dosyası bulunamadı. Klasör bağlı mı kontrol et.');return
        self.watch_run=self.lib.begin_view(id,restart);episode=self.lib.episode(id)
        self.media.stop();self.current=episode;self.loaded=False;self.resume_at=start_at if start_at is not None else episode['position'];self.subtitles=[];self.starts=[];self.external_path='';self.subtitle_request+=1;self.subtitle_timer.stop();self.subtitle_mode='off';self.external_items=[];self.subtitle_record=None;self.timeline=SubtitleTimeline();self.caption.setText('');self.error.hide();self.video.reset_frame();self.subtitle_add.setEnabled(True)
        self.preview.set_source(episode['path']);self.configure_intro(episode)
        self.title.setText(episode['series_name']+(f"  /  S{episode['season']:02} B{episode['number']:02} · {episode['name']}" if episode['kind']=='series' else ''))
        self.video.full_title.setText(episode['name'] if episode['kind'] == 'series' else episode['series_name'])
        self.diary.set_episode(episode);is_series=episode['kind']=='series';self.episodes_panel.setVisible(is_series and not self.full);self.diary.setVisible(is_series and not self.full);self.prev.setVisible(is_series);self.next.setVisible(is_series);self.prev.setEnabled(bool(self.lib.neighbor(id,-1)));self.next.setEnabled(bool(self.lib.neighbor(id,1)));self.seasons.blockSignals(True);self.seasons.clear()
        self.update_next_episode_button()
        for season in sorted({e['season'] for e in self.lib.episodes(episode['title_id'])}):self.seasons.addItem('Özel bölümler' if season==0 else f'{season}. sezon',season)
        self.seasons.setCurrentIndex(self.seasons.findData(episode['season']));self.seasons.blockSignals(False);self.render_episodes();self.scroll.verticalScrollBar().setValue(0)
        self.window.show_player();self.media.setSource(QUrl.fromLocalFile(episode['path']));self.restore_subtitles();self.media.setPlaybackRate(self.rate.currentData());self.media.play();self.video.reveal();self.video.setFocus();QTimer.singleShot(0,self.fit_surface)
    def render_episodes(self):
        clear(self.list_layout)
        if not self.current:return
        episodes=self.lib.episodes(self.current['title_id'],self.seasons.currentData())
        season_watched=bool(episodes) and all(ep['watched'] for ep in episodes)
        self.mark_season_button.setEnabled(bool(episodes) and not season_watched)
        self.mark_season_button.setText('Sezon izlendi' if season_watched else 'Sezonu izledim')
        for ep in episodes:
            if self.compact_episodes:
                frame=QFrame();active=ep['id']==self.current['id'];frame.setStyleSheet('QFrame{background:'+('#282828' if active else 'transparent')+';border:1px solid '+('rgba(255,255,255,55)' if active else 'transparent')+';border-radius:12px;}QLabel{border:0;background:transparent;}')
                detail=f"{ep['number']:02} · {ep['name']}\n{ep['description'] or 'Bölüm açıklaması eklenmedi.'}\n{clock(ep['duration'])}"+(' · İzlendi' if ep['watched'] else '')+(f" · {ep['play_count']} kez" if ep.get('play_count') else '')
                frame.setToolTip(detail);frame.setAccessibleName(ep['name']);frame.setAccessibleDescription(detail)
                row=QHBoxLayout(frame);row.setContentsMargins(9,9,9,9);row.setSpacing(8);index=text(f"{ep['number']:02}",'muted');index.setFixedWidth(24);row.addWidget(index)
                desc=QVBoxLayout();name=text(ep['name']);name.setWordWrap(True);name.setStyleSheet('font-size:12px;font-weight:650;border:0;background:transparent;');desc.addWidget(name);desc.addWidget(text('Şimdi oynatılıyor' if active else clock(ep['duration'])+(' · İzlendi' if ep['watched'] else ''),'muted'));row.addLayout(desc,1)
                play=icon_button('play','Baştan oynat' if active else 'Oynat',lambda checked=False,id=ep['id']:self.open(id,restart=bool(self.current and id==self.current['id'])));play.setEnabled(bool(ep['available']));row.addWidget(play);self.list_layout.addWidget(frame);continue
            frame=QFrame();frame.setObjectName('surface');r=QHBoxLayout(frame);r.setContentsMargins(12,10,14,10);r.setSpacing(16);image=text('');image.setFixedSize(130,74);pix=QPixmap(ep['thumb'])
            if not pix.isNull():image.setPixmap(pix.scaled(130,74,Qt.KeepAspectRatio,Qt.SmoothTransformation))
            else:image.setText(f"{ep['number']:02}");image.setAlignment(Qt.AlignCenter)
            r.addWidget(image);desc=QVBoxLayout();desc.addWidget(text(f"{ep['number']:02}  {ep['name']}"+('  · Şimdi oynatılıyor' if ep['id']==self.current['id'] else '')));desc.addWidget(text(ep['description'][:180] or 'Bölüm açıklaması eklenmedi.','muted'));desc.addWidget(text(clock(ep['duration'])+(' · İzlendi' if ep['watched'] else '')+(f" · {ep['play_count']} kez" if ep.get('play_count') else ''),'muted'));r.addLayout(desc,1);b=btn('Baştan oynat' if ep['id']==self.current['id'] else 'Oynat',lambda checked=False,id=ep['id']:self.open(id,restart=bool(self.current and id==self.current['id'])));b.setEnabled(bool(ep['available']));r.addWidget(b);self.list_layout.addWidget(frame)
    def mark_selected_season(self):
        season=self.seasons.currentData()
        if not self.current or season is None:return
        self.save()
        changed=self.lib.mark_season_watched(self.current['title_id'],season)
        self.render_episodes()
        self.diary.update_count()
        if changed:self.window.notice(f'{changed} bölüm izlendi olarak işaretlendi.')
    def update_next_episode_button(self):
        episode=self.lib.neighbor(self.current['id'],1) if self.current and self.current['kind']=='series' else None
        self.next_episode_button.setVisible(bool(episode) and not self.full)
        if episode:
            self.next_episode_button.setText(f"Sıradaki bölümü oynat · S{episode['season']:02} B{episode['number']:02}")
    def media_status(self,status):
        if status in (QMediaPlayer.LoadedMedia,QMediaPlayer.BufferedMedia) and not self.loaded:
            self.loaded=True
            if self.resume_at:self.media.setPosition(int(self.resume_at*1000));self.resume_at=0
        if status==QMediaPlayer.EndOfMedia:
            self.power.release()
            self.save(True)
            self.render_episodes()
            if self.current and self.auto.isChecked() and self.lib.neighbor(self.current['id'],1):
                current_run=self.watch_run
                QTimer.singleShot(300,lambda:self.autoplay_next(current_run))
    def autoplay_next(self,watch_run):
        if (self.loaded and self.isVisible() and self.watch_run==watch_run
                and self.auto.isChecked() and self.media.mediaStatus()==QMediaPlayer.EndOfMedia):
            self.neighbor(1)
    def position(self,pos):
        self.seek.setValue(pos)
        self.time.setText(f'{clock(pos/1000)} / {clock(self.media.duration()/1000)}');self.elapsed.setText(clock(pos/1000));self.remaining.setText(clock(self.media.duration()/1000))
        self.update_subtitle(pos)
        self.update_intro_button(pos)
    def duration(self,value):
        self.seek.setRange(0,max(0,value));self.seek.setSingleStep(5000);self.seek.setPageStep(30000)
        self.remaining.setText(clock(value/1000));self.intro_edit.setEnabled(value>0)
        self.update_intro_button(self.media.position())
    def seek_to(self, position):
        if self.current and self.media.isSeekable():
            self.effects.reset()
            self.media.setPosition(max(0,min(self.media.duration(),position)))
            self.save()
            self.video.reveal()
    def preview_seek(self, position, x):
        if self.current and self.media.isSeekable():
            self.preview.inspect(position,self.seek.maximum(),self.seek.mapTo(self.video,QPoint(x,0)))
    def configure_intro(self, episode):
        self.intro_generation+=1
        self.intro_range=None
        self.intro_skip.hide()
        self.intro_edit.setVisible(episode['kind']=='series')
        if episode['kind'] != 'series':
            return
        self.intro_range=saved_intro(self.lib,episode)
        if self.intro_range:
            return
        generation=self.intro_generation
        binaries=(media_bin('ffprobe'),media_bin('ffmpeg'))
        task=Task(lambda: (generation, automatic_intro(self.lib, episode,
                  lambda: generation!=self.intro_generation, binaries)))
        task.signals.done.connect(self.read_intro)
        QThreadPool.globalInstance().start(task)
    def intro_key(self):
        return 'intro_episode_'+str(self.current['id'])
    def read_intro(self,result):
        generation,bounds=result
        if generation==self.intro_generation:
            self.intro_range=bounds
            self.update_intro_button(self.media.position())
    def update_intro_button(self,position):
        if not hasattr(self,'intro_skip'):
            return
        bounds=self.intro_range
        visible=bool(bounds and self.current and self.current['kind']=='series' and
                     bounds[0]<=position<bounds[1]<=self.media.duration())
        if self.intro_skip.isHidden()==visible:
            self.intro_skip.setVisible(visible)
            self.video.arrange()
    def skip_intro(self):
        if self.intro_range:
            self.seek_to(self.intro_range[1])
    def edit_intro(self):
        if not self.current or self.current['kind']!='series' or self.media.duration()<=0:
            return
        playing=self.media.playbackState()==QMediaPlayer.PlayingState
        self.media.pause()
        limit=self.media.duration()/1000
        intro=self.intro_range
        initial=self.media.position()/1000
        dialog=QDialog(self)
        dialog.setWindowTitle('Bölümün intro aralığı')
        form=QFormLayout(dialog)
        start=QDoubleSpinBox();end=QDoubleSpinBox()
        for spin in (start,end):
            spin.setDecimals(1);spin.setRange(0,limit);spin.setSuffix(' sn')
        start.setValue(intro[0]/1000 if intro else min(initial,max(0,limit-1)))
        end.setValue(intro[1]/1000 if intro else min(limit,start.value()+60))
        form.addRow('Intro başlangıcı',start);form.addRow('Intro bitişi',end)
        actions=QDialogButtonBox(QDialogButtonBox.Save|QDialogButtonBox.Cancel)
        actions.button(QDialogButtonBox.Save).setText('Kaydet')
        actions.button(QDialogButtonBox.Cancel).setText('Vazgeç')
        actions.accepted.connect(dialog.accept);actions.rejected.connect(dialog.reject);form.addRow(actions)
        sync=lambda: actions.button(QDialogButtonBox.Save).setEnabled(end.value()>start.value() and round(end.value()*1000)<=self.media.duration())
        start.valueChanged.connect(sync);end.valueChanged.connect(sync);sync()
        if dialog.exec():
            self.intro_generation+=1
            self.intro_range=(round(start.value()*1000),round(end.value()*1000))
            self.lib.set_setting(self.intro_key(),json.dumps(dict(path=self.current['path'],start=self.intro_range[0],end=self.intro_range[1])))
            self.update_intro_button(self.media.position())
        if playing:self.media.play()
    def toggle(self):
        if self.media.playbackState()==QMediaPlayer.PlayingState:self.media.pause();self.save()
        elif self.current:self.media.play()
        self.video.reveal()
    def play_state(self,state):
        if state==QMediaPlayer.PlayingState and self.subtitle_mode=='external':self.subtitle_timer.start()
        else:self.subtitle_timer.stop()
        if state==QMediaPlayer.PlayingState:self.window.playback_busy.set()
        else:self.window.playback_busy.clear()
        if not self.power.update(state==QMediaPlayer.PlayingState):self.window.notice('Windows izleme sırasında uyanık kalma isteğini kabul etmedi.')
        playing=state==QMediaPlayer.PlayingState;set_player_icon(self.play_button,'pause' if playing else 'play');self.play_button.setToolTip('Duraklat' if playing else 'Oynat');self.play_button.setAccessibleName('Duraklat' if playing else 'Oynat');self.video.playing=playing;self.video.reveal()
    def jump(self,seconds):self.effects.reset();self.media.setPosition(max(0,min(self.media.duration(),self.media.position()+seconds*1000)));self.video.reveal()
    def neighbor(self,delta):
        if self.current:
            episode=self.lib.neighbor(self.current['id'],delta)
            if episode:self.open(episode['id'])
    def save(self,finished=False):
        self.diary.flush()
        if self.current and self.loaded:self.lib.save_progress(self.current['id'],self.media.position()/1000,self.media.duration()/1000,finished,self.watch_run);self.diary.update_count()
    def fullscreen(self):
        self.full=not self.full;self.header.setVisible(not self.full);self.episodes_panel.setVisible(not self.full and bool(self.current and self.current['kind']=='series'));self.diary.setVisible(not self.full and bool(self.current and self.current['kind']=='series'));self.body_layout.setContentsMargins(0,0,0,0) if self.full else self.body_layout.setContentsMargins(24,0,24,24)
        self.video.show_full_title = self.full
        self.update_next_episode_button();self.window.set_player_chrome(not self.full)
        if self.full:self.window.showFullScreen();self.window.statusBar().hide()
        else:self.window.showNormal();self.window.statusBar().show()
        QTimer.singleShot(0,self.fit_surface);self.video.reveal()
    def escape(self):
        if self.full:self.fullscreen()
        else:self.leave()
    def leave(self):
        self.save();self.media.stop();self.power.release();self.loaded=False
        self.stop_preview()
        self.video.reset_frame();self.subtitle_request+=1;self.subtitle_timer.stop();self.caption.setText('')
        if self.full:self.fullscreen()
        self.window.show_home()
    def stop_preview(self):
        self.intro_generation+=1
        self.intro_range=None
        self.intro_skip.hide()
        self.preview.set_source()
    def episode_list(self):
        # Inline list: this never opens another page or window.
        self.scroll.ensureWidgetVisible(self.episodes_panel)
    def update_subtitle(self,pos=None):
        if self.subtitle_mode=='external':
            self.caption.setText(self.timeline.at((self.media.position() if pos is None else pos)/1000))

    def tracks(self):
        # Updating the menu must never change the user's active subtitle source.
        for combo in (self.audio_tracks,self.subtitle_tracks):combo.blockSignals(True);combo.clear()
        for i,track in enumerate(self.media.audioTracks()):self.audio_tracks.addItem(track.stringValue(QMediaMetaData.Language) or track.stringValue(QMediaMetaData.Title) or f'Ses {i+1}',i)
        self.audio_tracks.setCurrentIndex(max(0,self.audio_tracks.findData(self.media.activeAudioTrack())))
        self.subtitle_tracks.addItem('Kapalı',-1)
        for i,track in enumerate(self.media.subtitleTracks()):self.subtitle_tracks.addItem(track.stringValue(QMediaMetaData.Language) or track.stringValue(QMediaMetaData.Title) or f'Altyazı {i+1}',i)
        if self.external_path:self.subtitle_tracks.addItem('Harici: '+(self.subtitle_record or {}).get('name',Path(self.external_path).name),-2)
        selected=-2 if self.subtitle_mode=='external' else self.media.activeSubtitleTrack() if self.subtitle_mode=='internal' else -1
        self.subtitle_tracks.setCurrentIndex(max(0,self.subtitle_tracks.findData(selected)))
        for combo in (self.audio_tracks,self.subtitle_tracks):combo.blockSignals(False)

    def set_audio(self):
        if self.audio_tracks.currentData() is not None:self.effects.reset();self.media.setActiveAudioTrack(self.audio_tracks.currentData())

    def remember_subtitle(self):
        if self.current and self.subtitle_record:
            self.subtitle_record['enabled']=self.subtitle_mode=='external'
            if self.current.get('path'):self.subtitle_record['video_path']=self.current['path']
            self.lib.set_setting('subtitle_episode_'+str(self.current['id']),json.dumps(self.subtitle_record,ensure_ascii=False))

    def set_subtitle(self):
        value=self.subtitle_tracks.currentData()
        if value is None:return
        self.subtitle_request+=1;self.subtitle_add.setEnabled(True)
        self.subtitle_timer.stop();self.caption.setText('')
        # Set ownership before touching the backend: disabling a track can emit an empty caption.
        if value==-2 and self.external_items:
            self.subtitle_mode='external';self.timeline=SubtitleTimeline(self.external_items)
            self.media.setActiveSubtitleTrack(-1);self.update_subtitle()
            if self.media.playbackState()==QMediaPlayer.PlayingState:self.subtitle_timer.start()
        else:
            self.subtitle_mode='off' if value==-1 else 'internal'
            self.timeline=SubtitleTimeline();self.media.setActiveSubtitleTrack(value)
        self.remember_subtitle()

    def restore_subtitles(self):
        try:record=json.loads(self.lib.setting('subtitle_episode_'+str(self.current['id']),'null'))
        except (ValueError,TypeError):record=None
        if not isinstance(record,dict) or not record.get('path'):return
        if record.get('video_path') and record['video_path']!=self.current.get('path'):return
        state=self.lib.state.resolve();path=(state/record['path']).resolve()
        if not path.is_relative_to(state/'subtitles'):return
        self.load_subtitles(path,record=record)

    def external_subtitles(self):
        path,_=QFileDialog.getOpenFileName(self,'Altyazı seç',str(Path(self.current['path']).parent) if self.current else '','Altyazı (*.srt *.vtt)',options=QFileDialog.DontUseNativeDialog)
        if path and self.current:self.load_subtitles(path)

    def load_subtitles(self,path,record=None):
        if not self.current:return
        self.subtitle_request+=1;request=self.subtitle_request;episode_id=self.current['id'];state=self.lib.state
        self.subtitle_add.setEnabled(False)
        def completed(result):
            if request!=self.subtitle_request or not self.current or self.current['id']!=episode_id:return
            self.subtitle_add.setEnabled(True)
            self.subtitle_record={key:result[key] for key in ('path','name')}
            if record:self.subtitle_record['name']=record.get('name',result['name'])
            self.external_path=str(state/result['path']);self.external_items=result['items'];self.subtitles=self.external_items;self.starts=[item[0] for item in self.external_items]
            enabled=record is None or record.get('enabled',True)
            self.subtitle_mode='external' if enabled else 'off';self.timeline=SubtitleTimeline(self.external_items if enabled else ())
            self.caption.setText('');self.media.setActiveSubtitleTrack(-1);self.tracks();self.video.arrange();self.update_subtitle()
            if enabled and self.media.playbackState()==QMediaPlayer.PlayingState:self.subtitle_timer.start()
            else:self.subtitle_timer.stop()
            self.remember_subtitle();self.window.notice('Altyazı bu bölüme kaydedildi.' if record is None else 'Bölümün kayıtlı altyazısı yüklendi.')
        def failed(message):
            if request==self.subtitle_request:
                self.subtitle_add.setEnabled(True);self.window.notice('Altyazı yüklenemedi: '+message)
        self.window.run(lambda:import_subtitles(path,state,episode_id),completed,failed)

    def internal_subtitle(self,value):
        if self.subtitle_mode=='internal':self.caption.setText(clean_caption(value))
    def on_error(self,error,message):self.subtitle_timer.stop();self.power.release();self.error.setText('Video açılamadı: '+message);self.error.show()
