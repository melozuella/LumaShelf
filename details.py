"""Local title details: cinematic overview, personal progress and compact seasons."""
from pathlib import Path
from PySide6.QtCore import Qt,QRectF,QTimer
from PySide6.QtGui import QPainter,QColor,QPen,QFont,QDesktopServices
from PySide6.QtCore import QUrl
from PySide6.QtWidgets import (QWidget,QFrame,QVBoxLayout,QHBoxLayout,QGridLayout,
    QPushButton,QDialog,QScrollArea,QSizePolicy,QStyle,QLayout,QLabel)
from widgets import Art,ContentTabs,text,btn,clock,cover,draw_cover
from native_theme import LIME,glyph_button
from ratings import RatingControl,Stars
from extras import SoundtrackPanel,MembershipDialog


DETAIL_STYLE='''
QLabel{background:transparent;}
QFrame#detailPanel{background:#151515;border:1px solid #383838;border-radius:18px;}
QWidget#detailStrip{background:transparent;border:0;}
QPushButton#detailTab{background:transparent;border:1px solid #3a3a3a;color:#b5b5b5;padding:10px 16px;}
QPushButton#detailTab:checked{background:#2b2b2b;border-color:#686868;color:#fff;font-weight:700;}
QPushButton#seasonTab{background:#191919;border:1px solid #383838;padding:10px 18px;}
QPushButton#seasonTab:checked{background:#303030;border-color:#6d6d6d;color:#fff;}
QFrame#episodeTile{background:#151515;border:1px solid #303030;border-radius:14px;}
QFrame#episodeTile[nextEpisode="true"]{background:#282828;border:1px solid #727272;}
QFrame#episodeTile:hover{border-color:#777;}
QLabel#detailTitle{font-size:43px;font-weight:800;color:#ffffff;background:transparent;}
QLabel#detailKicker{color:#eee;font-size:12px;font-weight:700;background:transparent;}
QLabel#detailNumber{color:#b5b5b5;font-size:25px;background:transparent;}
'''


def duration_label(seconds):
    minutes=int(max(0,seconds)//60)
    return f'{minutes//60} sa {minutes%60} dk' if minutes>=60 else f'{minutes} dk'


def playback_target(episodes):
    available=[e for e in episodes if e['available']]
    return (next((e for e in available if e['position']>0 and not e['watched']),None)
            or next((e for e in available if not e['watched']),None)
            or (available[0] if available else None))


class Artwork(QWidget):
    """DPI-aware fixed-size artwork, preserving the existing source file."""
    def __init__(self,path,width,height):
        super().__init__();self.path=path;self.setFixedSize(width,height);self.key=None
    def paintEvent(self,event):
        key=(self.width(),self.height(),self.devicePixelRatioF())
        if key!=self.key:self.pix=cover(self.path,*key);self.key=key
        p=QPainter(self);p.fillRect(self.rect(),QColor('#181818'))
        if not self.pix.isNull():draw_cover(p,self.pix,self.width(),self.height())


class ProgressRing(QWidget):
    def __init__(self,value):
        super().__init__();self.value=max(0,min(1,value));self.setFixedSize(78,78)
        self.setAccessibleName(f'İzleme ilerlemesi yüzde {round(self.value*100)}')
    def paintEvent(self,event):
        p=QPainter(self);p.setRenderHint(QPainter.Antialiasing);r=QRectF(5,5,68,68)
        p.setPen(QPen(QColor('#424242'),7));p.drawEllipse(r)
        p.setPen(QPen(QColor(LIME),7,Qt.SolidLine,Qt.RoundCap));p.drawArc(r,90*16,-round(self.value*360*16))
        p.setPen(QColor('#eee'));p.setFont(QFont('Manrope',15,QFont.Bold));p.drawText(self.rect(),Qt.AlignCenter,f'%{round(self.value*100)}')


class ElidedText(QLabel):
    def __init__(self,value,kind=None):
        super().__init__();self.full=value;self.setTextFormat(Qt.PlainText);self.setToolTip(value)
        self.setMinimumWidth(0);self.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Fixed)
        if kind:self.setObjectName(kind)
    def resizeEvent(self,event):
        self.setText(self.fontMetrics().elidedText(self.full,Qt.ElideRight,max(1,self.width())))
        super().resizeEvent(event)


class EpisodeGrid(QWidget):
    def __init__(self,cards):
        super().__init__();self.cards=cards;self.columns=0;self.grid=QGridLayout(self)
        self.grid.setContentsMargins(0,0,0,0);self.grid.setSpacing(14);self.arrange(3)
        self.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Fixed)
    def arrange(self,columns):
        if self.columns==columns:return
        while self.grid.count():self.grid.takeAt(0)
        for col in range(4):self.grid.setColumnStretch(col,0)
        for i,card in enumerate(self.cards):self.grid.addWidget(card,i//columns,i%columns)
        for col in range(columns):self.grid.setColumnStretch(col,1)
        self.columns=columns;self.setFixedHeight(max(1,(len(self.cards)+columns-1)//columns)*204+max(0,(len(self.cards)-1)//columns)*14)
    def resizeEvent(self,event):
        self.arrange(4 if self.width()>=1320 else 3 if self.width()>=1020 else 2 if self.width()>=600 else 1)
        super().resizeEvent(event)


class TitleDetail(QWidget):
    def __init__(self,window,title,season=None,tab=0):
        super().__init__();self.window=window;self.title=title;self.id=title['id'];self.series=title['kind']=='series'
        self.episodes=window.lib.episodes(self.id);self.target=playback_target(self.episodes)
        self.seasons=sorted({e['season'] for e in self.episodes});self.season=season if season in self.seasons else (self.target['season'] if self.target else self.seasons[0] if self.seasons else None)
        self.score_labels=[];self.night_palette=None;self.set_night_palette(False)
        root=QVBoxLayout(self);root.setSizeConstraint(QLayout.SetMinimumSize);root.setContentsMargins(0,0,0,0);root.setSpacing(0)
        self.hero=Art(title['backdrop']);self.hero.setFixedHeight(465)
        hero=QVBoxLayout(self.hero);hero.setContentsMargins(38,16,38,22);hero.setSpacing(12)
        back=QHBoxLayout();b=glyph_button('Kütüphaneye dön','back',window.show_home);back.addWidget(b);back.addStretch();hero.addLayout(back)
        main=QHBoxLayout();main.setSpacing(28);left=QVBoxLayout();left.setSpacing(8)
        left.addStretch();left.addWidget(text('DİZİ' if self.series else 'FİLM','detailKicker'))
        self.heading=text(title['name'],'detailTitle');self.heading.setMaximumWidth(640);left.addWidget(self.heading)
        meta=[title['year']] if title['year'] else []
        if self.series:
            meta.extend([f'{len(self.seasons)} sezon',f'{len(self.episodes)} bölüm'])
        elif self.episodes and self.episodes[0]['duration']:meta.append(duration_label(self.episodes[0]['duration']))
        if title['genres']:meta.append(title['genres'])
        left.addWidget(text(' · '.join(meta),'muted'))
        self.hero_score=self.rating_stars();left.addWidget(self.hero_score,0,Qt.AlignLeft)
        summary=title['description'] or 'Bu yapımın açıklamasını Yönetim ekranından ekleyebilirsin.'
        self.hero_summary=text(summary[:145]+('…' if len(summary)>145 else ''),'muted');self.hero_summary.setMaximumWidth(520);left.addWidget(self.hero_summary)
        actions=QHBoxLayout();self.play=glyph_button(self.play_label(),'play',self.play_current,'primary');actions.addWidget(self.play)
        actions.addStretch();left.addLayout(actions)
        secondary=QHBoxLayout();self.favorite=btn('',self.toggle_favorite);self.update_favorite();secondary.addWidget(self.favorite);secondary.addWidget(btn('Koleksiyona ekle',lambda:MembershipDialog(window,self.id).exec()));secondary.addStretch();left.addLayout(secondary)
        main.addLayout(left,1);main.addStretch();self.progress=self.progress_panel();hero.addLayout(main);root.addWidget(self.hero)
        self.strip=QWidget();self.strip.setObjectName('detailStrip');nav=QHBoxLayout(self.strip);nav.setContentsMargins(38,14,38,14);nav.setSpacing(10)
        nav.addWidget(Artwork(title['poster'],30,44));compact=text(title['name']);compact.setMaximumWidth(265);nav.addWidget(compact,1);nav.addSpacing(14)
        self.tabs=ContentTabs();self.tabs.tabBar().hide();self.tabs.setObjectName('titleDetailTabs')
        self.about=self.about_page();self.tabs.addTab(self.about,'Hakkında')
        if self.series:
            self.episode_page=self.episodes_page();self.tabs.addTab(self.episode_page,'Bölümler')
        self.music_page=QWidget();self.music_layout=QVBoxLayout(self.music_page);self.music_layout.setContentsMargins(0,0,0,0);self.music_loaded=False
        self.music_index=self.tabs.addTab(self.music_page,'Müzikler')
        self.nav_buttons=[]
        for index in range(self.tabs.count()):
            button=btn(self.tabs.tabText(index),lambda checked=False,i=index:self.tabs.setCurrentIndex(i));button.setObjectName('detailTab');button.setCheckable(True);self.nav_buttons.append(button);nav.addWidget(button)
        self.tabs.currentChanged.connect(self.select_tab);root.addWidget(self.strip);root.addWidget(self.tabs)
        self.select_tab(min(tab,self.tabs.count()-1));self.tabs.setCurrentIndex(min(tab,self.tabs.count()-1));self.update_scores()
    def resizeEvent(self,event):
        self.hero.setFixedHeight(485 if self.width()<1150 else 465)
        self.heading.setMaximumWidth(min(640,max(300,round(self.width()*.60))))
        super().resizeEvent(event)
    def set_night_palette(self,enabled):
        if self.night_palette==enabled:return
        style=DETAIL_STYLE
        if enabled:
            for old,new in {'#151515':'#211d1a','#101010':'#191511','#282828':'#29221e','#b5b5b5':'#c4b9ac'}.items():style=style.replace(old,new)
        self.setStyleSheet(style);self.night_palette=enabled
    def select_tab(self,index):
        if index==self.music_index and not self.music_loaded:
            self.music_loaded=True;self.music_layout.addWidget(SoundtrackPanel(self.window,self.id));self.tabs.schedule_fit()
        for i,b in enumerate(self.nav_buttons):b.setChecked(i==index)
    def play_label(self):
        if not self.target:return 'Video kaynağı ekle'
        if self.target['position'] and not self.target['watched']:return 'Kaldığın yerden izle'
        if all(e['watched'] for e in self.episodes):return 'Yeniden izle'
        return f"{self.target['number']}. bölümü izle" if self.series else 'Filmi izle'
    def play_current(self):
        if self.target:self.window.play_title(self.id)
        else:self.window.show_admin();self.window.admin.refresh(self.id)
    def update_favorite(self):self.favorite.setText('Favorilerimde' if self.title['favorite'] else 'Favorilere ekle')
    def toggle_favorite(self):
        self.title['favorite']=not self.title['favorite'];self.window.lib.update_title(self.id,favorite=self.title['favorite']);self.update_favorite()
    def rate(self):
        dialog=QDialog(self.window);dialog.setWindowTitle('Puanın');layout=QVBoxLayout(dialog);layout.setSpacing(16);layout.addWidget(text(self.title['name'],'section'));layout.addWidget(text('Beş üzerinden, yarım yıldız adımlarıyla.','muted'))
        control=RatingControl(self.title.get('rating'));layout.addWidget(control)
        control.changed.connect(self.save_rating);layout.addWidget(btn('Tamam',dialog.accept,True));dialog.exec()
    def rating_stars(self):
        stars=Stars(self.title.get('rating'))
        stars.setAccessibleName('Yapımın yıldız puanı')
        stars.changed.connect(self.save_rating)
        self.score_labels.append(stars)
        return stars
    def save_rating(self,value):
        self.window.lib.set_rating('title',self.id,value)
        self.title['rating']=value
        self.update_scores()
    def update_scores(self):
        for stars in self.score_labels:stars.setValue(self.title.get('rating'))
    def progress_panel(self):
        panel=QFrame();panel.setObjectName('detailPanel');panel.setMaximumWidth(290);panel.setMinimumHeight(350 if self.series else 270);layout=QVBoxLayout(panel);layout.setContentsMargins(20,20,20,20);layout.setSpacing(14)
        watched=sum(bool(e['watched']) for e in self.episodes);total=len(self.episodes)
        value=watched/total if total else 0
        if not self.series and self.episodes:
            e=self.episodes[0];value=1 if e['watched'] else min(1,e['position']/e['duration']) if e['duration'] else 0
        top=QHBoxLayout();top.setSpacing(14);top.addWidget(ProgressRing(value));copy=QVBoxLayout();copy.addWidget(text('İzleme ilerlemen','muted'));copy.addWidget(text(f'{watched}/{total} bölüm' if self.series else 'İzlendi' if watched else 'Devam ediyorsun' if value else 'Henüz başlamadın','section'));top.addLayout(copy,1);layout.addLayout(top)
        if self.series:
            remaining=sum(max(0,e['duration']-e['position']) for e in self.episodes if not e['watched'])
            layout.addWidget(text(f'{total-watched} bölüm kaldı'+(' · '+duration_label(remaining) if remaining else ''),'detailKicker'))
        elif self.episodes:layout.addWidget(text(clock(self.episodes[0]['position'])+' / '+clock(self.episodes[0]['duration']),'detailKicker'))
        line=QFrame();line.setFixedHeight(1);line.setStyleSheet('background:#363b50;');layout.addWidget(line)
        layout.addWidget(text('Yeniden izlemeye hazır' if total and watched==total else 'Sıradaki bölüm' if self.series else 'Video kaynağın','muted'))
        if self.target:
            if self.series:layout.addWidget(text(f"S{self.target['season']:02} · B{self.target['number']:02}",'detailKicker'))
            layout.addWidget(text(self.target['name'] if self.series else self.title['name']))
            if self.target['duration']:layout.addWidget(text(duration_label(self.target['duration']),'muted'))
        else:layout.addWidget(text('Henüz oynatılabilir video eklenmedi.','muted'))
        if self.series:
            layout.addWidget(text('Kütüphanendeki bölümlere göre','muted'))
            season_line=QHBoxLayout();season_line.setSpacing(10)
            for season in self.seasons[:4]:
                eps=[e for e in self.episodes if e['season']==season];season_line.addWidget(text(f"S{season} · {sum(bool(e['watched']) for e in eps)}/{len(eps)}",'muted'))
            layout.addLayout(season_line)
        return panel
    def about_page(self):
        page=QWidget();layout=QHBoxLayout(page);layout.setContentsMargins(38,32,38,30);layout.setSpacing(28);layout.setAlignment(Qt.AlignTop)
        poster=QVBoxLayout();poster.setSpacing(16);poster.addWidget(Artwork(self.title['poster'],174,252));poster.addWidget(self.rating_stars());poster.addStretch();layout.addLayout(poster)
        overview=QVBoxLayout();overview.setSpacing(16);overview.addWidget(text('Genel bakış','section'));overview.addWidget(text(self.title['description'] or 'Açıklama henüz eklenmedi.'));overview.addStretch();layout.addLayout(overview,1)
        facts=QWidget();facts.setFixedWidth(230);f=QVBoxLayout(facts);f.setContentsMargins(0,0,0,0);f.setSpacing(14);f.addWidget(self.progress);f.addWidget(text('Bilgiler','section'))
        rows=[('Yapım','Dizi' if self.series else 'Film')]
        if self.title['year']:rows.append(('Yıl',self.title['year']))
        if self.series:rows.append(('Kütüphane',f'{len(self.seasons)} sezon · {len(self.episodes)} bölüm'))
        elif self.episodes:rows.append(('Süre',duration_label(self.episodes[0]['duration'])))
        runs=self.title.get('completed_runs',0);rows.append(('Yeniden izleme',f'{runs} tam tur' if self.series else f'{runs} kez izlendi'))
        if self.title['genres']:rows.append(('Tür',self.title['genres']))
        for label,value in rows:
            f.addWidget(text(label,'muted'));f.addWidget(text(value));line=QFrame();line.setFixedHeight(1);line.setStyleSheet('background:#2b3042;');f.addWidget(line)
        if not self.series:
            e=self.episodes[0] if self.episodes else None;f.addWidget(text('Video kaynağı','muted'));source=text(Path(e['path']).name if e else 'Henüz seçilmedi');source.setToolTip(e['path'] if e else '');f.addWidget(source)
            if e:f.addWidget(text('İzlendi' if e['watched'] else 'İzlenmedi','muted'));f.addWidget(btn('İzlenmedi işaretle' if e['watched'] else 'İzlendi işaretle',lambda:self.window.mark(e)))
        if self.title['source_url']:
            f.addWidget(btn('Bilgi kaynağı · '+self.title['source'].upper(),lambda:QDesktopServices.openUrl(QUrl(self.title['source_url']))))
        f.addStretch();layout.addWidget(facts);return page
    def episodes_page(self):
        page=QWidget();layout=QVBoxLayout(page);layout.setContentsMargins(38,24,38,30);layout.setSpacing(20);layout.setAlignment(Qt.AlignTop)
        layout.addWidget(text('Bölümler','section'));seasons=QScrollArea();seasons.setWidgetResizable(True);seasons.setFixedHeight(64);seasons.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        body=QWidget();row=QHBoxLayout(body);row.setContentsMargins(0,0,0,0);row.setSpacing(10);self.season_buttons=[]
        for season in self.seasons:
            eps=[e for e in self.episodes if e['season']==season];label='Özel bölümler' if season==0 else f'{season}. Sezon';label+=f"   {sum(bool(e['watched']) for e in eps)}/{len(eps)}"
            button=btn(label,lambda checked=False,s=season:self.change_season(s));button.setObjectName('seasonTab');button.setCheckable(True);button.setChecked(season==self.season);self.season_buttons.append((season,button));row.addWidget(button)
        row.addStretch();seasons.setWidget(body);layout.addWidget(seasons)
        season_actions=QHBoxLayout()
        self.mark_season_button=btn('Sezonu izledim',lambda:self.window.mark_season(self.id,self.season))
        season_actions.addWidget(self.mark_season_button);season_actions.addStretch()
        layout.addLayout(season_actions)
        self.grid_holder=QVBoxLayout();self.grid_holder.setContentsMargins(0,0,0,0);layout.addLayout(self.grid_holder);self.populate_grid()
        return page
    def change_season(self,season):
        self.season=season
        for s,b in self.season_buttons:b.setChecked(s==season)
        self.populate_grid();self.tabs.schedule_fit()
    def populate_grid(self):
        while self.grid_holder.count():
            item=self.grid_holder.takeAt(0)
            widget=item.widget()
            if widget:widget.hide();widget.setParent(None);widget.deleteLater()
        items=[e for e in self.episodes if e['season']==self.season]
        season_watched=bool(items) and all(e['watched'] for e in items)
        self.mark_season_button.setText('Sezon izlendi' if season_watched else 'Sezonu izledim')
        self.mark_season_button.setEnabled(bool(items) and not season_watched)
        if not items:self.grid_holder.addWidget(text('Henüz bölüm yok. Yönetim ekranından sezon klasörü bağlayabilirsin.','muted'));return
        self.grid_holder.addWidget(EpisodeGrid([self.episode_card(e) for e in items]))
    def episode_card(self,e):
        card=QFrame();card.setObjectName('episodeTile');card.setProperty('episodeCard',True);card.setProperty('nextEpisode',bool(self.target and self.target['id']==e['id']));card.setFixedHeight(204)
        v=QVBoxLayout(card);v.setContentsMargins(16,12,16,14);v.setSpacing(7);header=QHBoxLayout();status='Dosyaya erişilemiyor' if not e['available'] else 'İzlendi' if e['watched'] else 'Sıradaki' if self.target and self.target['id']==e['id'] else 'İzlenmedi';header.addWidget(text(status,'detailKicker' if status=='Sıradaki' else 'muted'));header.addStretch();header.addWidget(text(f"{e['number']:02}",'detailNumber'));v.addLayout(header)
        name=ElidedText(e['name']);name.setStyleSheet('font-weight:700;background:transparent;');name.setFixedHeight(30);v.addWidget(name)
        desc=ElidedText(e['description'] or 'Bölüm açıklaması henüz eklenmedi.','muted');desc.setFixedHeight(24);v.addWidget(desc)
        actions=QHBoxLayout();actions.setSpacing(6);actions.addWidget(text(clock(e['duration']),'muted'));actions.addStretch();play=btn('Devam et' if e['position'] and not e['watched'] else 'Oynat',lambda:self.window.player.open(e['id']));play.setStyleSheet('padding:5px 10px;min-height:18px;');play.setEnabled(bool(e['available']));actions.addWidget(play)
        mark=QPushButton();mark.setCheckable(True);mark.setChecked(bool(e['watched']));mark.setFixedSize(36,36);mark.setStyleSheet('padding:3px;min-height:18px;')
        if e['watched']:mark.setIcon(self.style().standardIcon(QStyle.SP_DialogApplyButton))
        mark.setAccessibleName('İzlenmedi işaretle' if e['watched'] else 'İzlendi işaretle');mark.setToolTip(mark.accessibleName());mark.clicked.connect(lambda:self.window.mark(e));actions.addWidget(mark);v.addLayout(actions)
        return card
