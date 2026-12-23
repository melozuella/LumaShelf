from __future__ import annotations
import sys,os,json,traceback,threading
from pathlib import Path
from PySide6.QtCore import Qt,QTimer,QThreadPool,QLockFile,QUrl,Signal,QSize
from PySide6.QtGui import QFontDatabase,QFont,QPixmap,QIcon,QDesktopServices,QImage,QPainter,QColor,QKeySequence,QShortcut
from PySide6.QtWidgets import (QApplication,QMainWindow,QWidget,QVBoxLayout,QHBoxLayout,QStackedWidget,QScrollArea,QLineEdit,QFrame,QComboBox,QProgressBar,QFormLayout,QCheckBox,QFileDialog,QMessageBox,QTabWidget,QMenu,QGridLayout,QLayout,QDialog,QDialogButtonBox,QListWidget,QListWidgetItem,QSizePolicy)
from library import Library


from metadata import Metadata
from widgets import text,btn,clear,clock,Art,Poster,row_scroll,Task,ContentTabs
from native_theme import STYLE,glyph_button
from player import Player
from experience import HeroCarousel,ExperienceDialog,apply_vision
from admin import Admin,CreateDialog
from ratings import RatingControl
from soundtracks import Soundtracks
from extras import ProfileDialog,CollectionsView,MembershipDialog,SoundtrackPanel,avatar_icon

ASSETS=Path(getattr(sys,'_MEIPASS',Path(__file__).parent))/'assets'

class HomeShelfDialog(QDialog):
    def __init__(self, window, shelf=None):
        super().__init__(window)
        self.shelf = shelf
        self.setWindowTitle('Ana sayfa bölümünü düzenle' if shelf else 'Yeni ana sayfa bölümü')
        self.resize(510, 540)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(25, 23, 25, 21)
        layout.setSpacing(12)
        layout.addWidget(text(self.windowTitle(), 'section'))
        layout.addWidget(text('Bölüm adı'))
        self.name = QLineEdit(shelf['name'] if shelf else '')
        self.name.setMaxLength(60)
        self.name.setPlaceholderText('Örneğin: Tekrar izleyeceklerim')
        self.name.setAccessibleName('Bölüm adı')
        layout.addWidget(self.name)
        layout.addWidget(text('Ana sayfanda görmek istediğin dizileri ve filmleri seç.', 'muted'))
        self.items = QListWidget()
        self.items.setAccessibleName('Bölüme eklenecek diziler ve filmler')
        self.items.setIconSize(QSize(29, 41))
        existing = set(shelf['ids']) if shelf else set()
        titles = window.lib.titles()
        series = [t for t in titles if t['kind'] == 'series']
        movies = window.lib.ordered_movies([t for t in titles if t['kind'] == 'movie'])
        for title in (*series, *movies):
            kind = 'Dizi' if title['kind'] == 'series' else 'Film'
            item = QListWidgetItem(f"{title['name']} · {kind}")
            item.setData(Qt.UserRole, title['id'])
            item.setIcon(QIcon(title['poster']))
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Checked if title['id'] in existing else Qt.Unchecked)
            self.items.addItem(item)
        layout.addWidget(self.items, 1)
        self.error = text('', 'muted')
        self.error.hide()
        layout.addWidget(self.error)
        actions = QHBoxLayout()
        self.remove_requested = False
        if shelf:
            actions.addWidget(btn('Bölümü kaldır', self.remove_shelf))
        actions.addStretch()
        actions.addWidget(btn('Vazgeç', self.reject))
        actions.addWidget(btn('Kaydet', self.save_shelf, True))
        layout.addLayout(actions)

    def ids(self):
        return [item.data(Qt.UserRole) for index in range(self.items.count())
                if (item := self.items.item(index)).checkState() == Qt.Checked]

    def save_shelf(self):
        if not self.name.text().strip() or not self.ids():
            self.error.setText('Bir bölüm adı yaz ve en az bir içerik seç.')
            self.error.show()
            return
        self.accept()

    def remove_shelf(self):
        if QMessageBox.question(self, 'Bölüm kaldırılsın mı?',
                                'Seçtiğin içerikler kütüphanede kalır.') == QMessageBox.Yes:
            self.remove_requested = True
            self.accept()

class Settings(QWidget):
    def __init__(self,window):
        super().__init__();self.window=window;layout=QVBoxLayout(self);layout.setContentsMargins(42,26,42,24);layout.setSpacing(18);layout.addWidget(text('LumaShelf ayarları','heading'))

        self.music_auto=QCheckBox('Yeni içeriklerin soundtracklerini otomatik tara');self.music_auto.setChecked(window.lib.setting('soundtracks_auto','0')=='1');self.music_auto.toggled.connect(lambda value:(window.lib.set_setting('soundtracks_auto',int(value)),window.ensure_soundtracks()));layout.addWidget(self.music_auto);layout.addWidget(text('Katalog araması içerik adını iTunes / MusicBrainz’e gönderir.','muted'));layout.addWidget(text('Kütüphane verileri','section'));layout.addWidget(text(str(window.lib.state),'muted'));tools=QHBoxLayout();tools.addWidget(btn('Veri klasörünü aç',lambda:QDesktopServices.openUrl(QUrl.fromLocalFile(str(window.lib.state)))));tools.addWidget(btn('Veritabanı yedeği al',self.backup));tools.addStretch();layout.addLayout(tools)
        layout.addWidget(text('Klavye kısayolları','section'));layout.addWidget(text('Boşluk: oynat / duraklat    Sol / sağ: 10 saniye atla    F: tam ekran\nCtrl + sol / sağ: önceki / sonraki bölüm    Esc: tam ekrandan çık / kütüphaneye dön','muted'))
        layout.addWidget(text('TVmaze · CC BY-SA   /   Apple iTunes   /   IMDb   /   MusicBrainz','muted'));layout.addStretch()

    def backup(self):
        target,_=QFileDialog.getSaveFileName(self,'Veritabanını yedekle','LumaShelf-yedek.sqlite','SQLite (*.sqlite)')
        if not target:return
        import sqlite3
        with self.window.lib.lock:
            with sqlite3.connect(target) as destination:self.window.lib.db.backup(destination)
        self.window.notice('Veritabanı yedeklendi. Poster önbelleği ve video dosyaları bu yedeğe dahil değil.')

class Window(QMainWindow):
    soundtrackChanged=Signal(int)
    def __init__(self,lib):
        super().__init__();self.lib=lib;self.metadata=Metadata(lib);self.soundtracks=Soundtracks(lib);self.music_running=False;self.current_title=None;self.category='home';self.catalog_page=0;self.catalog_sort=lib.setting('catalog_sort','new');self.tasks=set();self.scanning=False;self.closing=False
        self.playback_busy=threading.Event();self.pool=QThreadPool(self);self.pool.setMaxThreadCount(2);self.setWindowTitle('LumaShelf');self.resize(1360,900);self.setMinimumSize(1020,720);self.setWindowIcon(QIcon(str(ASSETS/'lumashelf.ico')))
        self.root = QStackedWidget()
        self.setCentralWidget(self.root)
        shell = QWidget()
        shell_layout = QHBoxLayout(shell)
        shell_layout.setContentsMargins(0, 0, 0, 0)
        shell_layout.setSpacing(0)
        self.root.addWidget(shell)
        self.build_sidebar(shell_layout)
        content = QWidget()
        outer = QVBoxLayout(content)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        shell_layout.addWidget(content, 1)
        self.build_toolbar(outer)
        self.browser=QStackedWidget();outer.addWidget(self.browser,1);self.home_scroll=QScrollArea();self.home_scroll.setWidgetResizable(True);self.home_content=QWidget();self.home_layout=QVBoxLayout(self.home_content);self.home_layout.setSizeConstraint(QLayout.SetMinimumSize);self.home_layout.setContentsMargins(0,0,0,26);self.home_layout.setSpacing(22);self.home_scroll.setWidget(self.home_content);self.browser.addWidget(self.home_scroll)
        self.detail_scroll=QScrollArea();self.detail_scroll.setWidgetResizable(True);self.detail_content=QWidget();self.detail_layout=QVBoxLayout(self.detail_content);self.detail_layout.setContentsMargins(0,0,0,24);self.detail_layout.setSpacing(20);self.detail_scroll.setWidget(self.detail_content);self.browser.addWidget(self.detail_scroll)
        self.admin=Admin(self);self.browser.addWidget(self.admin);self.settings=Settings(self);self.browser.addWidget(self.settings);self.collections_view=CollectionsView(self);self.browser.addWidget(self.collections_view)
        self.player=Player(self)
        self.build_player_shell()
        self.watch=QTimer(self);self.watch.setInterval(30000);self.watch.timeout.connect(lambda:self.scan(automatic=True));self.watch.start();self.statusBar().showMessage('Yerel kütüphane · yalnızca bu bilgisayarda');self.show_home();apply_vision(self);QTimer.singleShot(1000,lambda:self.scan(automatic=True));QTimer.singleShot(1800,self.ensure_soundtracks)
    def build_sidebar(self, layout, *, player=False):
        from PySide6.QtSvgWidgets import QSvgWidget
        sidebar = QWidget()
        sidebar.setObjectName('sidebar')
        sidebar.setFixedWidth(204)
        nav = QVBoxLayout(sidebar)
        nav.setContentsMargins(16, 23, 16, 17)
        nav.setSpacing(6)
        identity = QHBoxLayout()
        identity.setContentsMargins(5, 0, 0, 0)
        logo = QSvgWidget(str(ASSETS/'lumashelf.svg'))
        logo.setFixedSize(32, 32)
        logo.setAccessibleName('LumaShelf logosu')
        identity.addWidget(logo)
        identity.addWidget(text('LumaShelf', 'brand'), 1)
        nav.addLayout(identity)
        nav.addSpacing(25)
        shortcuts = []
        entries = (
            ('home', 'Ana Sayfa', lambda: self.show_home('home')),
            ('library', 'Kütüphane', lambda: self.show_home('library')),
            ('collections', 'Koleksiyonlar', self.show_collections),
            ('admin', 'Yönetim', self.show_admin),
        )
        def return_then(callback):
            def open_page():
                if player:
                    self.player.leave()
                callback()
            return open_page
        for key, label, callback in entries:
            callback = return_then(callback)
            button = glyph_button(label, key, callback, 'nav')
            button.setCheckable(not player)
            nav.addWidget(button)
            shortcuts.append((key, button))
        if not player:
            self.nav = shortcuts
        nav.addStretch()
        nav.addWidget(glyph_button('Video ekle', 'plus', return_then(lambda: self.admin.show_add_video()), 'sidebarAction'))
        layout.addWidget(sidebar)
        return sidebar

    def build_player_shell(self):
        shell = QWidget()
        row = QHBoxLayout(shell)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        self.player_sidebar = self.build_sidebar(row, player=True)
        panel = QWidget()
        right = QVBoxLayout(panel)
        right.setContentsMargins(0, 0, 0, 0)
        right.setSpacing(0)
        self.player_toolbar = QWidget()
        self.player_toolbar.setObjectName('toolbar')
        bar = QHBoxLayout(self.player_toolbar)
        bar.setContentsMargins(24, 14, 24, 3)
        bar.addWidget(text('Oynatıcı', 'location'))
        bar.addStretch()
        search = btn('Ara   Ctrl K', self.search_from_player)
        bar.addWidget(search)
        right.addWidget(self.player_toolbar)
        right.addWidget(self.player, 1)
        row.addWidget(panel, 1)
        self.root.addWidget(shell)

    def search_from_player(self):
        self.player.leave()
        self.show_home('library')
        self.focus_search()

    def set_player_chrome(self, visible):
        self.player_sidebar.setVisible(visible)
        self.player_toolbar.setVisible(visible)

    def build_toolbar(self, layout):
        bar = QWidget()
        bar.setObjectName('toolbar')
        self.browser_toolbar = bar
        bar.setFixedHeight(71)
        top = QHBoxLayout(bar)
        top.setContentsMargins(32, 10, 32, 8)
        top.setSpacing(9)
        self.location = text('Ana Sayfa', 'location')
        top.addWidget(self.location)
        top.addStretch()
        self.search = QLineEdit()
        self.search.setObjectName('search')
        self.search.setPlaceholderText('Kütüphanede ara')
        self.search.setAccessibleName('Kütüphanede ara')
        self.search.setFixedWidth(190)
        self.search.textChanged.connect(self.search_changed)
        top.addWidget(self.search)
        self.search_shortcut = QShortcut(QKeySequence('Ctrl+K'), self)
        self.search_shortcut.activated.connect(self.focus_search)
        self.profile_button = btn('', lambda: None)
        self.profile_button.setObjectName('profile')
        menu = QMenu(self.profile_button)
        menu.addAction('Profili düzenle', lambda: ProfileDialog(self).exec())
        menu.addAction('NightView ve ses', self.show_experience)
        menu.addAction('Kütüphane yönetimi', self.show_admin)
        menu.addAction('Ayarlar', self.show_settings)
        self.profile_button.setMenu(menu)
        top.addWidget(self.profile_button)
        self.update_profile()
        layout.addWidget(bar)

    def set_navigation(self, key, title):
        self.browser_toolbar.setVisible(title != 'İçerik Ayrıntıları')
        self.location.setText(title)
        for name, button in self.nav:
            button.setChecked(name == key)

    def focus_search(self):
        if self.root.currentIndex() == 0:
            if self.browser_toolbar.isHidden():
                self.show_home('library')
            self.search.setFocus()
            self.search.selectAll()
        else:
            self.search_from_player()
    def notice(self,message):self.statusBar().showMessage(message,20000)
    def run(self,fn,done=None,failed=None):
        task=Task(fn);task.setAutoDelete(False);self.tasks.add(task);self.notice('İşlem sürüyor…')
        def finish(value):
            self.tasks.discard(task)
            if not self.closing and done:done(value)
            if self.closing and not self.tasks:self.close()
        def failure(error):
            self.tasks.discard(task);self.notice(error)
            if not self.closing and failed:failed(error)
            if self.closing and not self.tasks:self.close()
        task.signals.done.connect(finish);task.signals.failed.connect(failure);self.pool.start(task)
    def scan(self,title_id=None,automatic=False):
        if self.playback_busy.is_set():
            if not automatic:self.notice('Tarama için videoyu duraklat. Otomatik tarama daha sonra devam edecek.')
            return
        if self.scanning or self.closing or not self.lib.folders(title_id):return
        self.scanning=True
        def done(stats):
            self.scanning=False
            if stats.get('added') or stats.get('updated') or stats.get('missing') or not automatic:
                if self.root.currentIndex()==0 and self.browser.currentWidget()==self.home_scroll:self.refresh_home()
                if self.root.currentIndex()==0 and self.current_title and self.browser.currentWidget()==self.detail_scroll:self.open_title(self.current_title)
                if self.browser.currentWidget()==self.admin and not automatic:self.admin.refresh()
                message=f"Tarama: {stats['added']} yeni, {stats['updated']} güncellenen, {stats['missing']} erişilemeyen video."
                if stats.get('warnings'):message+=' '+stats['warnings'][0]
                self.notice(message)
        task=Task(lambda:self.lib.scan(title_id,progress=task.signals.progress.emit,should_yield=self.playback_busy.is_set));task.setAutoDelete(False);self.tasks.add(task);task.signals.progress.connect(lambda name:self.notice('Taranıyor: '+name))
        def finished(stats):self.tasks.discard(task);done(stats);self.finish_closing()
        def failed(error):self.tasks.discard(task);self.scanning=False;self.notice('Tarama hatası: '+error);self.finish_closing()
        task.signals.done.connect(finished);task.signals.failed.connect(failed);self.pool.start(task)
    def finish_closing(self):
        if self.closing and not self.tasks:self.close()
    def new_title(self):
        d=CreateDialog(self)
        if d.exec():
            id=self.lib.create_title(d.name.text(),d.kind.currentData());self.show_admin(id);self.ensure_soundtracks();self.notice('İçerik oluşturuldu. Video kaynağı sekmesinden dosyayı seç.' if d.kind.currentData()=='movie' else 'İçerik oluşturuldu. Sezon klasörleri sekmesinden klasör bağlayabilirsin.')
    def show_home(self,key=None):
        if isinstance(key,bool):key=None
        if key:
            self.category=key;self.catalog_page=0
            if key == 'home' and self.search.text():
                self.search.blockSignals(True)
                self.search.clear()
                self.search.blockSignals(False)
        elif self.category=='collections':self.category='home'
        self.root.setCurrentIndex(0);self.browser.setCurrentWidget(self.home_scroll);self.refresh_home()
    def show_admin(self,select=None):
        self.root.setCurrentIndex(0)
        self.browser.setCurrentWidget(self.admin)
        self.set_navigation('admin', 'Yönetim')
        self.admin.refresh(None if isinstance(select,bool) else select)
    def show_experience(self):ExperienceDialog(self).exec()
    def show_settings(self):
        self.root.setCurrentIndex(0)
        self.browser.setCurrentWidget(self.settings)
        self.set_navigation(None, 'Ayarlar')
    def show_player(self):self.root.setCurrentIndex(1)
    def search_changed(self):
        self.catalog_page=0
        if self.browser.currentWidget()!=self.home_scroll:self.show_home('library')
        else:self.refresh_home()
    def refresh_all(self):
        if self.browser.currentWidget()==self.admin:self.admin.refresh()
        if self.root.currentIndex()==0 and self.browser.currentWidget()==self.home_scroll:self.refresh_home()
        self.ensure_soundtracks()
        if self.root.currentIndex()==0 and self.current_title and self.browser.currentWidget()==self.detail_scroll:self.open_title(self.current_title)
    def section(self, title, widgets, height, kind=None, *, inset=32, action=None):
        group = self.shelf_group(title, widgets, height, kind, inset=inset, action=action)
        self.home_layout.addWidget(group)

    def shelf_group(self, title, widgets, height, kind=None, *, inset=0, action=None):
        group = QWidget()
        column = QVBoxLayout(group)
        column.setContentsMargins(inset, 0, inset, 0)
        column.setSpacing(7)
        area = row_scroll(widgets, height)
        head = QHBoxLayout()
        head.setSpacing(7)
        head.addWidget(text(title, 'section'))
        head.addStretch()
        if kind in ('series', 'movie'):
            head.addWidget(btn('Tümünü gör', lambda checked=False: self.show_home(kind)))
        if action:
            head.addWidget(action)
        for arrow in area.navigation(group):
            head.addWidget(arrow)
        column.addLayout(head)
        column.addWidget(area)
        if kind:
            self.shelves[kind] = area
        return group

    def library_poster(self, item, reorder=False):
        card = Poster(item, lambda checked=False: self.open_title(item['id']))
        if reorder:
            card.enable_reorder(self.move_movie, self.step_movie)
        return card

    def step_movie(self, source, delta):
        ids = [movie['id'] for movie in self.lib.ordered_movies(
            [title for title in self.lib.titles() if title['kind'] == 'movie'])]
        if source in ids and 0 <= (index := ids.index(source) + delta) < len(ids):
            self.move_movie(source, ids[index], delta > 0, focus=True)

    def move_movie(self, source, target, after, focus=False):
        if not self.lib.move_movie(source, target, after):
            return

        def refresh():
            if self.closing or self.browser.currentWidget() != self.home_scroll:
                return
            self.refresh_home()
            self.notice('Film sırası kaydedildi.')
            if focus:
                for poster in self.home_content.findChildren(Poster):
                    if poster.isVisible() and poster.item.get('id') == source:
                        poster.setFocus()
                        if 'movie' in self.shelves:
                            self.shelves['movie'].ensureWidgetVisible(poster)
                        break

        QTimer.singleShot(0, self, refresh)

    def custom_shelves(self):
        try:
            rows = json.loads(self.lib.setting('home_movie_shelves', '[]'))
        except (TypeError, ValueError):
            return []
        if not isinstance(rows, list):
            return []
        return [row for row in rows if isinstance(row, dict) and isinstance(row.get('name'), str)
                and isinstance(row.get('ids'), list) and all(isinstance(id, int) for id in row['ids'])]

    def edit_home_shelf(self, index=None):
        shelves = self.custom_shelves()
        shelf = shelves[index] if index is not None and 0 <= index < len(shelves) else None
        dialog = HomeShelfDialog(self, shelf)
        if not dialog.exec():
            return
        entry = {'name': dialog.name.text().strip(), 'ids': dialog.ids()}
        if shelf is None:
            shelves.append(entry)
        elif dialog.remove_requested:
            del shelves[index]
        else:
            shelves[index] = entry
        self.lib.set_setting('home_movie_shelves', json.dumps(shelves, ensure_ascii=False))
        self.refresh_home()

    def home_shelves(self, titles, saved_scrolls):
        frame = QWidget()
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(32, 0, 32, 0)
        layout.setSpacing(10)
        heading = QHBoxLayout()
        heading.addWidget(text('Kütüphanenden', 'section'))
        heading.addStretch()
        heading.addWidget(glyph_button('Bölüm ekle', 'plus', lambda: self.edit_home_shelf()))
        layout.addLayout(heading)
        movies = self.lib.ordered_movies([t for t in titles if t['kind'] == 'movie'])
        for kind, label, items in (
            ('series', 'Diziler', [t for t in titles if t['kind'] == 'series']),
            ('movie', 'Filmler', movies),
        ):
            cards = [self.library_poster(item, kind == 'movie') for item in items]
            if not cards and titles:
                continue
            if not cards:
                cards = [text('Henüz içerik eklenmedi.', 'muted')]
            layout.addWidget(self.shelf_group(label, cards, 336, kind))
        self.home_layout.addWidget(frame)
        title_by_id = {title['id']: title for title in titles}
        for index, shelf in enumerate(self.custom_shelves()):
            edit = glyph_button('Düzenle', 'edit', lambda checked=False, i=index: self.edit_home_shelf(i))
            items = [title_by_id[id] for id in shelf['ids'] if id in title_by_id]
            if not items:
                self.section(shelf['name'], [text('Bu bölümde gösterilecek içerik yok.', 'muted')], 60, f'personal:{index}', action=edit)
                continue
            cards = [self.library_poster(item) for item in items]
            self.section(shelf['name'], cards, 336, f'personal:{index}', action=edit)
        for kind, area in self.shelves.items():
            if position := saved_scrolls.get(kind):
                QTimer.singleShot(0, area, lambda area=area, position=position: area.horizontalScrollBar().setValue(position))

    def render_filters(self):
        frame = QWidget()
        row = QHBoxLayout(frame)
        row.setContentsMargins(32, 3, 32, 1)
        row.setSpacing(8)
        for label, value in (('Tümü', 'library'), ('Diziler', 'series'), ('Filmler', 'movie'), ('Favoriler', 'favorites')):
            button = btn(label, lambda checked=False, key=value: self.show_home(key))
            button.setObjectName('filter')
            button.setCheckable(True)
            button.setChecked(self.category == value or (self.category == 'home' and value == 'library'))
            row.addWidget(button)
        row.addStretch()
        self.home_layout.addWidget(frame)

    def refresh_home(self):
        if self.closing:return
        shelf_values = {kind: area.horizontalScrollBar().value() for kind, area in getattr(self, 'shelves', {}).items()}
        self.shelves = {}
        clear(self.home_layout);titles=self.lib.titles();query=self.search.text().casefold().strip()
        browsing_home = self.category == 'home' and not query
        self.set_navigation('home' if browsing_home else 'library', 'Ana Sayfa' if browsing_home else 'Kütüphane')
        filtered=[t for t in titles if (self.category in ('home','library','favorites') or t['kind']==self.category) and (self.category!='favorites' or t['favorite']) and (not query or query in (t['name']+' '+t['genres']+' '+t['description']).casefold())]
        if self.category=='home' and not query:
            ongoing=self.lib.continue_watching()
            if titles:
                frame = QWidget()
                banner = QVBoxLayout(frame)
                banner.setContentsMargins(32, 0, 32, 0)
                resume = {}
                for episode in ongoing:
                    resume.setdefault(episode['title_id'], episode)
                hero_titles = sorted(titles, key=lambda item: (item['id'] not in resume, not bool(item.get('available_count'))))
                self.hero = HeroCarousel(self, [dict(title, _resume=resume.get(title['id'])) for title in hero_titles[:12]])
                banner.addWidget(self.hero)
                self.home_layout.addWidget(frame)
            if ongoing:self.section('İzlemeye devam et',[Poster(e,lambda checked=False,id=e['id']:self.player.open(id),True) for e in ongoing],224)
            self.home_shelves(titles, shelf_values)
            self.home_layout.addStretch()
            return
        self.render_filters()
        if self.category=='favorites':
            episodes=[e for e in self.lib.favorite_episodes() if not query or query in (e['series_name']+' '+e['name']).casefold()]
            if episodes:self.section('Favori bölümlerin',[Poster(e,lambda checked=False,id=e['id']:self.player.open(id),True) for e in episodes],224)
            if episodes and not filtered:self.home_layout.addStretch();return
        if not filtered:
            box=QWidget();v=QVBoxLayout(box);v.setContentsMargins(48,20,48,35);v.addWidget(text('Burada senin seçtiklerin olacak.' if not titles else 'Eşleşen içerik bulunamadı.','section'));v.addWidget(text('Yönetimden içerik oluşturup bir klasör bağladığında posterler ve bölümler burada görünür.' if not titles else 'Aramayı veya kategoriyi değiştir.','muted'));self.home_layout.addWidget(box)
        else:
            enriched=[]
            for t in filtered:
                if not t['poster']:
                    first=self.lib.one('SELECT thumb FROM episodes WHERE title_id=? AND thumb<>? ORDER BY season,number LIMIT 1',(t['id'],''));t=dict(t);t['thumb']=first['thumb'] if first else ''
                enriched.append(t)
            self.catalog_grid(enriched)
        self.home_layout.addStretch()
    def catalog_grid(self,items):
        group=QWidget();v=QVBoxLayout(group);v.setSizeConstraint(QLayout.SetMinimumSize);v.setContentsMargins(38,0,38,0);v.setSpacing(18)
        head=QHBoxLayout();head.addWidget(text(f'{len(items)} içerik','section'));head.addStretch();sort=QComboBox();sort.setAccessibleName('Kütüphaneyi sırala')
        movie_view = self.category == 'movie'
        if movie_view:sort.addItem('Kendi sıram','custom')
        for label,key in [('Son eklenenler','new'),('Ada göre · A–Z','name'),('Yıla göre','year'),('Puanına göre','rating')]:sort.addItem(label,key)
        active_sort = self.catalog_sort if sort.findData(self.catalog_sort) >= 0 else 'new'
        sort.setCurrentIndex(sort.findData(active_sort));sort.currentIndexChanged.connect(lambda _:self.sort_catalog(sort.currentData()));head.addWidget(sort);v.addLayout(head)
        if active_sort=='custom':items=self.lib.ordered_movies(items)
        elif active_sort=='name':items=sorted(items,key=lambda t:t['name'].casefold())
        elif active_sort=='year':items=sorted(items,key=lambda t:t.get('year') or '',reverse=True)
        elif active_sort=='rating':items=sorted(items,key=lambda t:t.get('rating') or 0,reverse=True)
        size=24;pages=max(1,(len(items)+size-1)//size);self.catalog_page=min(self.catalog_page,pages-1);grid=QGridLayout();grid.setHorizontalSpacing(18);grid.setVerticalSpacing(22)
        columns=max(1,(self.home_scroll.viewport().width()-76)//196)
        for col in range(columns):grid.setColumnStretch(col,1)
        for i,t in enumerate(items[self.catalog_page*size:(self.catalog_page+1)*size]):grid.addWidget(self.library_poster(t,movie_view and active_sort=='custom'),i//columns,i%columns,Qt.AlignLeft)
        v.addLayout(grid);nav=QHBoxLayout();prev=btn('Önceki',lambda:self.page_catalog(-1));prev.setEnabled(self.catalog_page>0);nxt=btn('Sonraki',lambda:self.page_catalog(1));nxt.setEnabled(self.catalog_page<pages-1);nav.addWidget(prev);nav.addStretch();nav.addWidget(text(f'Sayfa {self.catalog_page+1} / {pages}','muted'));nav.addStretch();nav.addWidget(nxt);v.addLayout(nav);self.home_layout.addWidget(group)
    def sort_catalog(self,key):
        self.catalog_sort=key;self.lib.set_setting('catalog_sort',key);self.catalog_page=0;self.refresh_home()
    def page_catalog(self,delta):
        self.catalog_page=max(0,self.catalog_page+delta);self.refresh_home();self.home_scroll.verticalScrollBar().setValue(0)
    def resizeEvent(self,event):
        super().resizeEvent(event)
        if hasattr(self,'browser') and hasattr(self,'home_scroll') and self.browser.currentWidget()==self.home_scroll and (self.category!='home' or self.search.text().strip()):
            if not hasattr(self,'catalog_resize'):
                self.catalog_resize=QTimer(self);self.catalog_resize.setSingleShot(True);self.catalog_resize.timeout.connect(self.refresh_home)
            self.catalog_resize.start(160)
    def play_title(self,id):
        episodes=[e for e in self.lib.episodes(id) if e['available']]
        if not episodes:self.notice('Önce bu içeriğe video klasörü bağla.');return
        ongoing=next((e for e in episodes if e['position']>0 and not e['watched']),None);target=ongoing or next((e for e in episodes if not e['watched']),episodes[0]);self.player.open(target['id'])
    def open_title(self,id,season=None):
        from details import TitleDetail
        title=self.lib.title(id)
        if not title:self.show_home();return
        previous=getattr(self,'detail_view',None)
        same=bool(previous and self.current_title==id and self.browser.currentWidget()==self.detail_scroll)
        tab=previous.tabs.currentIndex() if same else 0
        selected=season if season is not None else previous.season if same else None
        scroll=self.detail_scroll.verticalScrollBar().value() if same else 0
        self.current_title=id;self.root.setCurrentIndex(0);self.browser.setCurrentWidget(self.detail_scroll);clear(self.detail_layout)
        self.set_navigation('home' if self.category == 'home' else 'library', 'İçerik Ayrıntıları')
        self.detail_view=TitleDetail(self,title,selected,tab);self.detail_layout.addWidget(self.detail_view)
        self.detail_layout.addStretch();QTimer.singleShot(0,lambda:self.detail_scroll.verticalScrollBar().setValue(scroll));self.ensure_soundtracks()
    def favorite(self,id):
        title=self.lib.title(id);self.lib.update_title(id,favorite=not title['favorite']);self.open_title(id)
    def mark(self,episode):self.lib.mark(episode['id'],not episode['watched']);self.open_title(episode['title_id'],episode['season'])
    def mark_season(self,title_id,season):
        changed=self.lib.mark_season_watched(title_id,season)
        self.open_title(title_id,season)
        if changed:self.notice(f'{changed} bölüm izlendi olarak işaretlendi.')
    def update_profile(self):
        name=self.lib.setting('profile_name','İzleyici');self.profile_button.setText(name[:14]);self.profile_button.setIcon(avatar_icon(self.lib.setting('profile_avatar'),name));self.profile_button.setIconSize(__import__('PySide6.QtCore',fromlist=['QSize']).QSize(32,32));self.profile_button.setAccessibleName('Profil: '+name)
    def show_collections(self):
        self.category='collections';self.root.setCurrentIndex(0);self.browser.setCurrentWidget(self.collections_view);self.collections_view.index()
        self.set_navigation('collections', 'Koleksiyonlar')
    def ensure_soundtracks(self):
        if self.closing or self.playback_busy.is_set() or self.music_running or os.environ.get('LUMASHELF_DISABLE_NETWORK')=='1' or self.lib.setting('soundtracks_auto','0')!='1':return
        ids=[t['id'] for t in self.lib.titles() if self.soundtracks.due(t)]
        if not ids:return
        self.music_running=True
        def scan():
            done=[]
            for id in ids:
                if self.closing:break
                if self.playback_busy.is_set():break
                message=self.soundtracks.scan(id);done.append((id,message))
            return done
        def complete(items):
            self.music_running=False
            for id,message in items:self.soundtrackChanged.emit(id)
            if items:self.notice(items[-1][1])
        def failed(message):self.music_running=False;self.notice('Soundtrack taraması tamamlanamadı: '+message)
        self.run(scan,complete,failed)
    def closeEvent(self,event):
        QApplication.instance().removeEventFilter(self.player.key_filter)
        self.closing=True;self.watch.stop();self.player.save();self.player.media.stop();self.player.stop_preview();self.player.power.release();self.player.effects.reset();self.player.loaded=False
        if self.tasks:
            self.closing=True;self.setEnabled(False);self.notice('Arka plan işlemi tamamlanınca kapanacak…');event.ignore();return
        self.player.save_timer.stop()

        self.lib.close();event.accept()

def main():
    app=QApplication(sys.argv);app.setApplicationName('LumaShelf');app.setApplicationVersion('0.1.0');app.setStyle('Fusion');QFontDatabase.addApplicationFont(str(ASSETS/'Manrope.ttf'));app.setFont(QFont('Manrope',10));app.setStyleSheet(STYLE)
    base=Path(sys.executable).parent if getattr(sys,'frozen',False) else Path(__file__).parent
    state=base/'data'
    if '--state-dir' in sys.argv:state=Path(sys.argv[sys.argv.index('--state-dir')+1])
    state.mkdir(parents=True,exist_ok=True);lock=QLockFile(str(state/'lumashelf.lock'));lock.setStaleLockTime(0)
    if not lock.tryLock(100):QMessageBox.information(None,'LumaShelf','LumaShelf zaten açık. Önce açık pencereyi kullan.');return 0
    lib=Library(state);window=Window(lib)


    window.show()

    if '--play-id' in sys.argv:
        episode_id=int(sys.argv[sys.argv.index('--play-id')+1]);window.player.audio.setVolume(0 if '--mute' in sys.argv else .8);QTimer.singleShot(300,lambda:window.player.open(episode_id))

    if '--screenshot' in sys.argv:
        target=sys.argv[sys.argv.index('--screenshot')+1];QTimer.singleShot(3500 if '--play-id' in sys.argv else 1200,lambda:(window.grab().save(target),window.close()))
    result=app.exec();lock.unlock();return result

if __name__=='__main__':
    raise SystemExit(main())
