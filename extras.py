"""Collections, profile, personal episode diary and soundtrack panels."""
from pathlib import Path
import uuid
from PySide6.QtCore import Qt,QTimer,QSize,QRectF
from PySide6.QtGui import QImage,QPixmap,QPainter,QPainterPath,QIcon,QColor,QDesktopServices,QPen
from PySide6.QtCore import QUrl
from PySide6.QtWidgets import (QWidget,QDialog,QVBoxLayout,QHBoxLayout,QFormLayout,QLineEdit,QTextEdit,QPlainTextEdit,QLabel,QCheckBox,QListWidget,QListWidgetItem,QFileDialog,QMessageBox,QScrollArea,QGridLayout,QFrame,QAbstractButton)
from widgets import text,btn,clear,Art,Poster,row_scroll,clock,cover,draw_cover
from ratings import RatingControl,Stars,score_text,stars_path


def local_image(window,path):
    image=QImage(path)
    if image.isNull():raise ValueError('Görsel okunamadı.')
    target=window.lib.cache/(uuid.uuid4().hex+'.jpg');image.save(str(target),'JPG');return str(target)

def avatar_icon(path,name,size=40):
    pix=QPixmap(size,size);pix.fill(Qt.transparent);p=QPainter(pix);p.setRenderHint(QPainter.Antialiasing);clip=QPainterPath();clip.addEllipse(0,0,size,size);p.setClipPath(clip);image=QPixmap(path) if path else QPixmap()
    if image.isNull():p.fillRect(pix.rect(),QColor('#292a2d'));p.setPen(QColor('#f0f0f0'));font=p.font();font.setBold(True);font.setPixelSize(size//2);p.setFont(font);p.drawText(pix.rect(),Qt.AlignCenter,(name or 'İ')[:1].upper())
    else:p.drawPixmap(pix.rect(),image.scaled(size,size,Qt.KeepAspectRatioByExpanding,Qt.SmoothTransformation))
    p.end();return QIcon(pix)

class ProfileDialog(QDialog):
    def __init__(self,window):
        super().__init__(window);self.window=window;self.avatar=window.lib.setting('profile_avatar')
        self.setWindowTitle('LumaShelf · Profil ve tercihler');self.resize(800,535);self.setMinimumSize(700,470)
        outer=QVBoxLayout(self);outer.setContentsMargins(28,26,28,24);outer.setSpacing(18)
        outer.addWidget(text('Profil ve tercihler','heading'));outer.addWidget(text('Kaldığın yer, kendi kütüphanen.','muted'))
        columns=QHBoxLayout();columns.setSpacing(20);outer.addLayout(columns,1)
        profile=QFrame();profile.setObjectName('profileCard');profile.setFixedWidth(240);card=QVBoxLayout(profile);card.setContentsMargins(22,28,22,24);card.setSpacing(14)
        self.preview=QLabel();self.preview.setFixedSize(96,96);card.addWidget(self.preview,0,Qt.AlignHCenter)
        self.display_name=text(window.lib.setting('profile_name','İzleyici'),'section');self.display_name.setAlignment(Qt.AlignCenter);card.addWidget(self.display_name)
        local=text('Yerel profil','muted');local.setAlignment(Qt.AlignCenter);card.addWidget(local);card.addWidget(btn('Profil resmi seç',self.choose))
        titles=window.lib.titles();series=sum(title['kind']=='series' for title in titles);stats=QHBoxLayout()
        for value,label in [(len(titles),'İçerik'),(series,'Dizi'),(len(titles)-series,'Film')]:
            column=QVBoxLayout();number=text(value,'section');number.setAlignment(Qt.AlignCenter);caption=text(label,'muted');caption.setAlignment(Qt.AlignCenter);column.addWidget(number);column.addWidget(caption);stats.addLayout(column)
        card.addStretch();card.addLayout(stats);columns.addWidget(profile)
        preferences=QFrame();preferences.setObjectName('profilePreferences');v=QVBoxLayout(preferences);v.setContentsMargins(26,26,26,24);v.setSpacing(16)
        v.addWidget(text('Profilin','section'));v.addWidget(text('Görünen ad','muted'));self.name=QLineEdit(window.lib.setting('profile_name','İzleyici'));self.name.setMaxLength(40);self.name.setPlaceholderText('Kullanıcı adın');v.addWidget(self.name)
        v.addWidget(text('Bu profil ve izleme geçmişin bilgisayarındaki kütüphanede saklanır.','muted'));v.addStretch()
        v.addWidget(text('İzleme deneyimi','section'));v.addWidget(text('Görüntü, ses ve oynatma tercihlerini deneyim ayarlarından düzenle.','muted'));v.addWidget(btn('Deneyim ayarlarını aç',window.show_experience));columns.addWidget(preferences,1)
        actions=QHBoxLayout();actions.addStretch();actions.addWidget(btn('Vazgeç',self.reject));actions.addWidget(btn('Profili kaydet',self.save,True));outer.addLayout(actions)
        self.setStyleSheet('QFrame#profileCard,QFrame#profilePreferences{background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #1a1b1d,stop:1 #101112);border:1px solid #303134;border-radius:20px;} QFrame#profileCard QLabel,QFrame#profilePreferences QLabel{background:transparent;}')
        self.name.textChanged.connect(self.update_preview);self.update_preview()
    def update_preview(self,*args):
        name=self.name.text().strip() or 'İzleyici';self.preview.setPixmap(avatar_icon(self.avatar,name,96).pixmap(96,96));self.display_name.setText(name)
    def choose(self):
        path,_=QFileDialog.getOpenFileName(self,'Profil resmi seç','','Görsel (*.png *.jpg *.jpeg *.webp)')
        if path:
            try:self.avatar=local_image(self.window,path);self.update_preview()
            except ValueError as e:self.window.notice(str(e))
    def save(self):
        name=self.name.text().strip()
        if not name:self.window.notice('Kullanıcı adını yaz.');self.name.setFocus();return
        self.window.lib.set_setting('profile_name',name);self.window.lib.set_setting('profile_avatar',self.avatar);self.window.update_profile();self.accept()

class CollectionDialog(QDialog):
    def __init__(self,window,id=None):
        super().__init__(window);self.window=window;self.id=id;item=window.lib.one('SELECT * FROM collections WHERE id=?',(id,)) if id else {};self.poster=(item or {}).get('poster','');self.backdrop=(item or {}).get('backdrop','');self.setWindowTitle('Koleksiyonu düzenle' if id else 'Yeni koleksiyon');self.resize(650,650);v=QVBoxLayout(self);v.setSpacing(12);form=QFormLayout();self.name=QLineEdit((item or {}).get('name',''));self.name.setPlaceholderText('Örneğin: Avatar evreni');self.desc=QTextEdit();self.desc.setMaximumHeight(95);self.desc.setPlainText((item or {}).get('description',''));form.addRow('Koleksiyon adı',self.name);form.addRow('Açıklama',self.desc);v.addLayout(form)
        images=QHBoxLayout();images.addWidget(btn('Poster seç',lambda:self.image('poster')));images.addWidget(btn('Otomatik poster',self.auto_poster));images.addWidget(btn('Vitrin görseli seç',lambda:self.image('backdrop')));self.art_state=text('Poster seçildi' if self.poster else 'Otomatik · koleksiyondaki içerik posteri','muted');images.addWidget(self.art_state);v.addLayout(images);v.addWidget(text('Aynı evrenden dizi ve filmleri seç','section'));self.members=QListWidget();chosen={t['id'] for t in window.lib.collection_items(id)} if id else set()
        for title in window.lib.titles():
            item=QListWidgetItem(title['name']);item.setData(Qt.UserRole,title['id']);item.setFlags(item.flags()|Qt.ItemIsUserCheckable);item.setCheckState(Qt.Checked if title['id'] in chosen else Qt.Unchecked);self.members.addItem(item)
        v.addWidget(self.members,1);row=QHBoxLayout();row.addStretch();row.addWidget(btn('Vazgeç',self.reject));row.addWidget(btn('Kaydet',self.save,True));v.addLayout(row)
    def auto_poster(self):
        self.poster='';self.art_state.setText('Otomatik · koleksiyondaki içerik posteri')
    def image(self,field):
        path,_=QFileDialog.getOpenFileName(self,'Koleksiyon görseli seç','','Görsel (*.png *.jpg *.jpeg *.webp)')
        if path:
            try:setattr(self,field,local_image(self.window,path));self.art_state.setText('Poster seçildi' if self.poster else 'Vitrin seçildi')
            except ValueError as e:self.window.notice(str(e))
    def save(self):
        ids=[self.members.item(i).data(Qt.UserRole) for i in range(self.members.count()) if self.members.item(i).checkState()==Qt.Checked]
        try:self.id=self.window.lib.save_collection(self.name.text(),self.desc.toPlainText(),self.poster,self.backdrop,ids,self.id);self.accept()
        except ValueError as e:self.window.notice(str(e))

class MembershipDialog(QDialog):
    def __init__(self,window,title_id):
        super().__init__(window);self.window=window;self.title_id=title_id;self.setWindowTitle('Koleksiyonlara ekle');self.resize(420,430);v=QVBoxLayout(self);v.addWidget(text('Bir içerik birden fazla koleksiyonda olabilir.','muted'));self.items=QListWidget();v.addWidget(self.items,1)
        for c in window.lib.collections():
            member=window.lib.one('SELECT 1 FROM collection_titles WHERE collection_id=? AND title_id=?',(c['id'],title_id));item=QListWidgetItem(c['name']);item.setData(Qt.UserRole,c['id']);item.setFlags(item.flags()|Qt.ItemIsUserCheckable);item.setCheckState(Qt.Checked if member else Qt.Unchecked);self.items.addItem(item)
        if not self.items.count():v.addWidget(text('Önce Koleksiyonlar bölümünde bir koleksiyon oluştur.','muted'))
        row=QHBoxLayout();row.addWidget(btn('Vazgeç',self.reject));row.addWidget(btn('Kaydet',self.save,True));v.addLayout(row)
    def save(self):
        for i in range(self.items.count()):
            item=self.items.item(i);id=item.data(Qt.UserRole)
            if item.checkState()==Qt.Checked:self.window.lib.execute('INSERT OR IGNORE INTO collection_titles VALUES(?,?)',(id,self.title_id))
            else:self.window.lib.execute('DELETE FROM collection_titles WHERE collection_id=? AND title_id=?',(id,self.title_id))
        self.accept()

class CollectionCard(QAbstractButton):
    def __init__(self, title, count, paths, action, automatic=False):
        super().__init__()
        self.title, self.count = title, count
        self.paths = list(dict.fromkeys(path for path in paths if path))[:3]
        self.automatic = automatic
        self.setFixedSize(286, 202)
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName(title)
        self.setAccessibleDescription(count)
        self.clicked.connect(action)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        frame = QPainterPath()
        frame.addRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 9, 9)
        painter.setClipPath(frame)
        painter.fillRect(self.rect(), QColor('#141516'))
        painter.fillRect(0, 0, 286, 140, QColor('#1b1c1e'))
        tiles = ([(0, 0, 286, 140)] if len(self.paths) == 1 else
                 [(0, 0, 188, 140), (190, 0, 96, 140)] if len(self.paths) == 2 else
                 [(0, 0, 188, 140), (190, 0, 96, 69), (190, 71, 96, 69)])
        artwork_visible=False
        for path, (x, y, width, height) in zip(self.paths, tiles):
            image = cover(path, width, height, self.devicePixelRatioF())
            if not image.isNull():
                artwork_visible=True
                painter.save()
                painter.setClipRect(x, y, width, height, Qt.IntersectClip)
                painter.translate(x, y)
                draw_cover(painter, image, width, height)
                painter.restore()
        if self.automatic:
            painter.fillPath(stars_path(QRectF(120, 43, 46, 46)), QColor('#cccccc'))
        elif not artwork_visible:
            painter.setPen(QPen(QColor('#a0a0a3'),2))
            painter.drawRoundedRect(QRectF(123,44,38,32),4,4)
            painter.setBrush(QColor('#1b1c1e'))
            painter.drawRoundedRect(QRectF(128,51,38,32),4,4)
            painter.setBrush(Qt.NoBrush)
        painter.setPen(QColor('#ececee'))
        painter.setFont(self.font())
        title = painter.fontMetrics().elidedText(self.title, Qt.ElideRight, 239)
        painter.drawText(13, 164, title)
        painter.setPen(QColor('#a2a3a6'))
        painter.drawText(13, 186, self.count)
        painter.drawLine(261, 167, 266, 172);painter.drawLine(266, 172, 261, 177)
        painter.setClipping(False)
        painter.setPen(QColor('#cccccc' if self.underMouse() or self.hasFocus() else '#38393c'))
        painter.drawPath(frame)

    def enterEvent(self,event):
        self.update();super().enterEvent(event)

    def leaveEvent(self,event):
        self.update();super().leaveEvent(event)


class CollectionsView(QScrollArea):
    def __init__(self,window):
        super().__init__();self.window=window;self.lib=window.lib;self.current=None;self.setWidgetResizable(True);self.body=QWidget();self.layout=QVBoxLayout(self.body);self.layout.setContentsMargins(38,24,38,30);self.layout.setSpacing(22);self.setWidget(self.body)
    def index(self):
        self.current=None;clear(self.layout)
        head=QHBoxLayout();head.addWidget(text('Koleksiyonların','heading'));head.addStretch()
        head.addWidget(btn('Yeni koleksiyon',self.create,True));self.layout.addLayout(head)
        items=self.lib.collections()
        if not items:self.layout.addWidget(text('Bir koleksiyon oluşturup film ve dizilerini bir araya getir.','muted'))
        self.cards=[];self.columns=0;self.grid=QGridLayout()
        self.grid.setSpacing(18);self.grid.setAlignment(Qt.AlignLeft|Qt.AlignTop)
        for item in items:
            members=self.lib.collection_items(item['id'])
            artwork=[item['backdrop'] or item['poster']]+[member['backdrop'] or member['poster'] for member in members]
            self.cards.append(CollectionCard(item['name'],f"{item['item_count']} içerik",artwork,
                              lambda checked=False,id=item['id']:self.show_collection(id)))
        total=len(self.lib.five_star_episodes())
        self.cards.append(CollectionCard('5 Yıldızlık Bölümler',f'{total} bölüm',[],lambda:self.show_collection(-1), automatic=True))
        self.layout.addLayout(self.grid);self.layout.addStretch();self.arrange_cards()
    def arrange_cards(self):
        if self.current is not None or not getattr(self,'cards',None):
            return
        columns=max(1,(self.viewport().width()-76+18)//304)
        if columns==self.columns:
            return
        while self.grid.count():self.grid.takeAt(0)
        for index,card in enumerate(self.cards):
            self.grid.addWidget(card,index//columns,index%columns,Qt.AlignLeft)
        self.columns=columns
    def resizeEvent(self,event):
        super().resizeEvent(event)
        self.arrange_cards()
    def create(self):
        d=CollectionDialog(self.window)
        if d.exec():self.show_collection(d.id)
    def edit(self):
        if not self.current or self.current<0:return
        d=CollectionDialog(self.window,self.current)
        if d.exec():self.show_collection(self.current)
    def remove(self):
        if self.current and self.current>0 and QMessageBox.question(self,'Koleksiyon kaldırılsın mı?','Yalnızca koleksiyon kaldırılır; diziler, filmler ve dosyaların korunur.')==QMessageBox.Yes:self.lib.remove_collection(self.current);self.index()
    def show_collection(self,id):
        self.current=id;clear(self.layout);row=QHBoxLayout();row.addWidget(btn('‹ Koleksiyonlar',self.index));row.addStretch()
        if id>0:row.addWidget(btn('Düzenle',self.edit));row.addWidget(btn('Koleksiyonu kaldır',self.remove))
        self.layout.addLayout(row)
        if id==-1:
            self.layout.addWidget(text('5 Yıldızlık Bölümler','heading'));self.layout.addWidget(text('Oynatma sayfasında tam 5 yıldız verdiğin bölümler burada otomatik toplanır.','muted'));episodes=self.lib.five_star_episodes()
            if not episodes:self.layout.addWidget(text('Henüz 5 yıldızlı bölüm yok.','muted'))
            for ep in episodes:
                card=QWidget();r=QHBoxLayout(card);r.setContentsMargins(0,8,0,8);pic=text('');pic.setFixedSize(160,90);pix=QPixmap(ep['thumb'])
                if not pix.isNull():pic.setPixmap(pix.scaled(160,90,Qt.KeepAspectRatio,Qt.SmoothTransformation))
                r.addWidget(pic);v=QVBoxLayout();v.addWidget(text(ep['series_name']+f" · S{ep['season']:02} B{ep['number']:02}"));v.addWidget(text(ep['name'],'section'));v.addWidget(text(ep['note'][:140] or '5 / 5','muted'));r.addLayout(v,1);b=btn('Bölümü izle',lambda checked=False,id=ep['id']:self.window.player.open(id),True);b.setEnabled(bool(ep['available']));r.addWidget(b);self.layout.addWidget(card)
        else:
            c=self.lib.collection(id)
            if not c:self.index();return
            hero=Art(c['backdrop'] or c['poster']);hero.setFixedHeight(260);v=QVBoxLayout(hero);v.setContentsMargins(26,20,26,24);v.addStretch();v.addWidget(text(c['name'],'heading'));v.addWidget(text(c['description'],'muted'));self.layout.addWidget(hero);items=self.lib.collection_items(id)
            if items:self.layout.addWidget(row_scroll([Poster(t,lambda checked=False,n=t['id']:self.window.open_title(n)) for t in items],346))
            else:self.layout.addWidget(text('Düzenle düğmesinden bu koleksiyona dizi ve film ekle.','muted'))
        self.layout.addStretch()

class EpisodeDiary(QWidget):
    def __init__(self,player):
        super().__init__();self.player=player;self.lib=player.lib;self.id=None;self.loading=False;v=QVBoxLayout(self);v.setContentsMargins(0,0,0,0);v.setSpacing(8);head=QHBoxLayout();head.addWidget(text('Bölüm puanın','section'));head.addStretch();self.count=text('','muted');head.addWidget(self.count);self.favorite=QCheckBox('Favori bölüm');self.favorite.toggled.connect(self.set_favorite);head.addWidget(self.favorite);v.addLayout(head);self.rating=RatingControl();self.rating.changed.connect(self.rate);v.addWidget(self.rating);v.addWidget(text('Kısa notun','muted'));self.note=QPlainTextEdit();self.note.setPlaceholderText('Bu bölüm hakkında bir not bırak…');self.note.setMaximumHeight(78);self.note.setAccessibleName('Bölüm için kısa kişisel not');v.addWidget(self.note);self.timer=QTimer(self);self.timer.setSingleShot(True);self.timer.setInterval(700);self.timer.timeout.connect(self.flush);self.note.textChanged.connect(self.changed)
    def set_episode(self,ep):
        self.flush();self.loading=True;self.id=ep['id'];self.rating.setValue(ep.get('rating'));self.favorite.setChecked(bool(ep.get('favorite')));self.note.setPlainText(ep.get('note',''));self.loading=False;self.update_count()
    def update_count(self):
        if not self.id:return
        ep=self.lib.episode(self.id);n=ep['play_count'] if ep else 0;self.count.setText(f'{n} kez izlendi'+(f' · {n-1} tekrar' if n>1 else '') if n else 'Henüz tamamlanmadı')
    def rate(self,value):
        if self.id and not self.loading:self.lib.set_rating('episode',self.id,value)
    def set_favorite(self,value):
        if self.id and not self.loading:self.lib.set_episode_favorite(self.id,value)
    def changed(self):
        if not self.loading:self.timer.start()
    def flush(self):
        self.timer.stop()
        if self.id and not self.loading:self.lib.save_note(self.id,self.note.toPlainText())

class SoundtrackPanel(QWidget):
    def __init__(self,window,title_id):
        super().__init__();self.window=window;self.title_id=title_id;v=QVBoxLayout(self);v.setContentsMargins(16,18,16,20);v.setSpacing(14);title=window.lib.title(title_id);row=QHBoxLayout();self.query=QLineEdit(title.get('music_query') or title['name']);self.query.setPlaceholderText('Özgün dizi / film adı');row.addWidget(self.query,1);self.scan=btn('Soundtrack tara',self.rescan,True);row.addWidget(self.scan);v.addLayout(row);v.addWidget(text('Katalogdaki gerçek parça adları ve sanatçılar alınır. YouTube/Spotify arama düğmeleri arama sonuçlarını açar; resmî doğrudan parça bağlantısı olduğu iddia edilmez. Sahne düğmesi yalnızca doğrulanmış bölüm ve dakika varsa görünür.','muted'));self.status=text('','muted');v.addWidget(self.status);self.rows=QVBoxLayout();self.rows.setSpacing(14);v.addLayout(self.rows);v.addStretch();window.soundtrackChanged.connect(self.on_change);self.refresh()
    def on_change(self,id):
        if id==self.title_id:self.refresh();self.scan.setEnabled(True)
    def refresh(self):
        clear(self.rows);lib=self.window.lib;items=lib.soundtrack_items(self.title_id);last=lib.one('SELECT * FROM soundtrack_scan WHERE title_id=?',(self.title_id,));self.status.setText((last['message'] if last else 'Otomatik soundtrack taraması bekleniyor.')+f'  · {len(items)} kayıtlı parça')
        for t in items:
            frame=QFrame();frame.setObjectName('surface');r=QVBoxLayout(frame);r.setContentsMargins(16,12,16,12);r.addWidget(text(t['name'],'section'));r.addWidget(text(t['artist']+' · '+t['album'],'muted'));links=QHBoxLayout();links.addWidget(btn('YouTube’da ara',lambda checked=False,url=t['youtube_url']:QDesktopServices.openUrl(QUrl(url))));links.addWidget(btn('Spotify’da ara',lambda checked=False,url=t['spotify_url']:QDesktopServices.openUrl(QUrl(url))));links.addWidget(btn('Parça kaynağı',lambda checked=False,url=t['source_url']:QDesktopServices.openUrl(QUrl(url))));links.addStretch();r.addLayout(links)
            for cue in lib.cues(t['id']):
                line=QHBoxLayout();line.addWidget(text(f"S{cue['season']:02} B{cue['number']:02} · {clock(cue['seconds'])}",'muted'));go=btn('Sahneye git',lambda checked=False,e=cue['episode_id'],s=cue['seconds']:self.window.player.open(e,start_at=s),True);go.setEnabled(bool(cue['available']));line.addWidget(go);line.addWidget(btn('Zaman kaynağı',lambda checked=False,url=cue['source_url']:QDesktopServices.openUrl(QUrl(url))));line.addStretch();r.addLayout(line)
            self.rows.addWidget(frame)
    def rescan(self):
        self.window.lib.update_title(self.title_id,music_query=self.query.text().strip());self.scan.setEnabled(False);self.status.setText('Soundtrack kataloğu taranıyor…')
        def done(message):self.scan.setEnabled(True);self.window.notice(message);self.window.soundtrackChanged.emit(self.title_id)
        def failed(message):self.scan.setEnabled(True);self.status.setText('Tarama tamamlanamadı: '+message)
        self.window.run(lambda:self.window.soundtracks.scan(self.title_id,True),done,failed)
