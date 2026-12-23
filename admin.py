from pathlib import Path
import shutil,uuid
from PySide6.QtCore import Qt,QUrl,QSize
from PySide6.QtGui import QDesktopServices,QPixmap,QImage,QIcon
from PySide6.QtWidgets import (QWidget,QVBoxLayout,QHBoxLayout,QSplitter,QListWidget,QListWidgetItem,QTabWidget,QFormLayout,QLineEdit,QTextEdit,QComboBox,QSpinBox,QCheckBox,QLabel,QDialog,QFileDialog,QTableWidget,QTableWidgetItem,QHeaderView,QMessageBox,QDialogButtonBox,QScrollArea,QFrame)
from widgets import text,btn,clear,clock
from library import plain as plain_text,VIDEO_EXT


class AddVideoDialog(QDialog):
    """Native source selection, using the library's existing import and scan paths."""
    def __init__(self,window):
        super().__init__(window)
        self.window=window;self.path='';self.snapshot=None;self.closed=False;self.generation=0;self.title_id=None
        self.setWindowTitle('LumaShelf · Kütüphaneye ekle');self.resize(960,800);self.setMinimumSize(800,740)
        outer=QVBoxLayout(self);outer.setContentsMargins(28,26,28,24);outer.setSpacing(14)
        outer.addWidget(text('Kütüphaneye ekle','heading'));outer.addWidget(text('Film dosyası veya sezon klasörü bağla.','muted'))
        columns=QHBoxLayout();columns.setSpacing(20);outer.addLayout(columns,1)
        main=QVBoxLayout();main.setSpacing(16);columns.addLayout(main,1)
        panel=QFrame();panel.setMinimumHeight(190);panel.setObjectName('importDrop');drop=QVBoxLayout(panel);drop.setContentsMargins(26,30,26,30);drop.setSpacing(14)
        heading=text('Bir sonraki hikâyeni seç','section');heading.setAlignment(Qt.AlignCenter);drop.addWidget(heading)
        hint=text('Tek bir film dosyası veya dizi için bir sezon klasörü.','muted');hint.setAlignment(Qt.AlignCenter);drop.addWidget(hint)
        buttons=QHBoxLayout();buttons.addStretch();buttons.addWidget(btn('Film videosu seç',self.choose_movie,True));buttons.addWidget(btn('Dizi klasörü seç',self.choose_folder));buttons.addStretch();drop.addLayout(buttons)
        self.source_label=text('Henüz kaynak seçilmedi','muted');self.source_label.setAlignment(Qt.AlignCenter);self.source_label.setTextInteractionFlags(Qt.TextSelectableByMouse);main.addWidget(panel);main.addWidget(self.source_label)
        fields=QFormLayout();fields.setSpacing(12);self.kind=QComboBox();self.kind.addItem('Dizi / sezon klasörü','series');self.kind.addItem('Film / tek video','movie');fields.addRow('İçerik türü',self.kind)
        self.target=QComboBox();fields.addRow('Kütüphane kaydı',self.target);self.name=QLineEdit();self.name.setPlaceholderText('İçerik adı');fields.addRow('Yeni içerik adı',self.name)
        self.season=QSpinBox();self.season.setRange(0,999);self.season.setValue(1);fields.addRow('Varsayılan sezon',self.season);main.addLayout(fields)
        preview_row=QHBoxLayout();self.preview_button=btn('Eşleşmeleri önizle',self.preview);preview_row.addWidget(self.preview_button);preview_row.addStretch();main.addLayout(preview_row)
        self.table=QTableWidget(0,4);self.table.setMinimumHeight(100);self.table.setHorizontalHeaderLabels(['Dosya','Sezon','Bölüm','Okunan ad']);self.table.horizontalHeader().setSectionResizeMode(0,QHeaderView.Stretch);self.table.setEditTriggers(QTableWidget.NoEditTriggers);self.table.setSelectionBehavior(QTableWidget.SelectRows);main.addWidget(self.table,1)
        aside=QFrame();aside.setObjectName('importSteps');aside.setFixedWidth(230);steps=QVBoxLayout(aside);steps.setContentsMargins(22,24,22,24);steps.setSpacing(12)
        steps.addWidget(text('NASIL ÇALIŞIR?','muted'))
        for number,title,body in [('01','Dosyalarını seç','Tek film dosyası veya sezon klasörü.'),('02','Eşleşmeleri kontrol et','Sezon ve bölüm numaraları dosya adından okunur.'),('03','İzlemeye başla','Video kaynağın bağlanır ve kütüphanen taranır.')]:
            steps.addWidget(text(number,'muted'));steps.addWidget(text(title));steps.addWidget(text(body,'muted'))
        steps.addStretch();steps.addWidget(text('Dosyaların yerinde kalır. Klasöre sonradan eklenen videolar otomatik taranır.','muted'));columns.addWidget(aside)
        self.note=text('MP4, MKV, AVI ve desteklenen diğer video biçimleri.','muted');outer.addWidget(self.note)
        actions=QHBoxLayout();actions.addWidget(btn('Vazgeç',self.reject));actions.addStretch();self.add_button=btn('Bağla ve tara',self.submit,True);actions.addWidget(self.add_button);outer.addLayout(actions)
        self.setStyleSheet('QFrame#importDrop{background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #1b1c1e,stop:1 #101112);border:1px dashed #494a4d;border-radius:20px;} QFrame#importSteps{background:#111213;border:1px solid #292a2d;border-radius:20px;} QFrame#importDrop QLabel,QFrame#importSteps QLabel{background:transparent;}')
        self.kind.currentIndexChanged.connect(self.kind_changed);self.target.currentIndexChanged.connect(self.target_changed);self.season.valueChanged.connect(self.invalidate);self.finished.connect(self.finished_dialog);self.kind_changed()
    def finished_dialog(self,*args):self.closed=True;self.generation+=1
    def invalidate(self,*args):
        self.snapshot=None;self.generation+=1;self.add_button.setEnabled(bool(self.path) and self.kind.currentData()=='movie')
    def kind_changed(self,*args):
        self.path='';self.source_label.setText('Henüz kaynak seçilmedi');self.table.setRowCount(0);self.invalidate();movie=self.kind.currentData()=='movie';self.season.setEnabled(not movie);self.preview_button.setEnabled(not movie)
        self.target.blockSignals(True);self.target.clear();self.target.addItem('Yeni içerik oluştur',None)
        for title in self.window.lib.titles():
            if title['kind']==self.kind.currentData():self.target.addItem(title['name'],title['id'])
        self.target.blockSignals(False);self.target_changed()
    def target_changed(self,*args):self.name.setEnabled(self.target.currentData() is None)
    def choose_movie(self):
        path,_=QFileDialog.getOpenFileName(self,'Film videosunu seç','','Video ('+' '.join('*'+ext for ext in sorted(VIDEO_EXT))+')')
        if path:
            self.kind.setCurrentIndex(1);self.set_source(path);self.table.setRowCount(1)
            for col,value in enumerate([Path(path).name,'—','—','Tek film dosyası']):self.table.setItem(0,col,QTableWidgetItem(value))
            self.add_button.setEnabled(True);self.note.setText('Yalnızca seçilen film dosyası bağlanır. Aynı klasördeki diğer videolar eklenmez.')
    def choose_folder(self):
        path=QFileDialog.getExistingDirectory(self,'Dizi sezon klasörü seç')
        if path:self.kind.setCurrentIndex(0);self.set_source(path);self.preview()
    def set_source(self,path):
        self.path=path;self.source_label.setText(path);self.invalidate()
        if not self.name.text().strip():self.name.setText(Path(path).stem if self.kind.currentData()=='movie' else Path(path).name)
    def preview(self):
        if not self.path or not Path(self.path).is_dir():self.note.setText('Önce bir dizi klasörü seç.');return
        self.invalidate();token=self.generation;signature=(self.path,self.season.value());self.note.setText('Dosyalar okunuyor…')
        def done(items):
            if self.closed or token!=self.generation:return
            self.snapshot=signature;self.table.setRowCount(len(items));seen=set();duplicates=0
            for row,item in enumerate(items):
                pair=(item['season'],item['number']);duplicates+=int(pair in seen);seen.add(pair)
                for col,value in enumerate([Path(item['path']).name,item['season'],item['number'],item['name']]):self.table.setItem(row,col,QTableWidgetItem(str(value)))
            self.note.setText(f'{len(items)} video bulundu. '+(f'{duplicates} tekrar eden bölüm numarası taramada atlanır. ' if duplicates else '')+'Dosyalar yerinde kalır.');self.add_button.setEnabled(bool(items))
        def failed(message):
            if not self.closed and token==self.generation:self.note.setText(message)
        self.window.run(lambda:self.window.lib.preview({'path':signature[0],'season':signature[1]}),done,failed)
    def submit(self):
        movie=self.kind.currentData()=='movie'
        if not self.path:return
        if movie and (not Path(self.path).is_file() or Path(self.path).suffix.lower() not in VIDEO_EXT):self.note.setText('Desteklenen bir film videosu seç.');return
        if not movie and self.snapshot!=(self.path,self.season.value()):self.note.setText('Seçim değişti; eşleşmeleri yeniden önizle.');return
        title_id=self.target.currentData()
        if title_id is None and not self.name.text().strip():self.note.setText('Yeni içeriğin adını yaz.');self.name.setFocus();return
        try:
            if title_id is None:title_id=self.window.lib.create_title(self.name.text(),self.kind.currentData())
            if movie:self.window.lib.set_movie_source(title_id,self.path)
            else:self.window.lib.add_folder(title_id,self.path,self.season.value())
        except Exception as exc:self.note.setText(str(exc));return
        self.title_id=title_id;self.accept()


class CreateDialog(QDialog):
    def __init__(self,parent):
        super().__init__(parent);self.setWindowTitle('LumaShelf · Yeni içerik');self.setMinimumWidth(450);layout=QVBoxLayout(self);layout.setSpacing(16);layout.addWidget(text('Kütüphanene bir yer aç','section'));form=QFormLayout()
        self.name=QLineEdit();self.name.setPlaceholderText('Örneğin: Kuzey Işıkları');form.addRow('İçerik adı',self.name)
        self.kind=QComboBox();self.kind.addItem('Dizi / sezonlu içerik','series');self.kind.addItem('Film / tek video','movie');form.addRow('Tür',self.kind);layout.addLayout(form)
        layout.addWidget(text('Dosyalarını bir sonraki adımda bağlayacaksın. Dosyalar taşınmaz.','muted'));self.error=text('');layout.addWidget(self.error);actions=QHBoxLayout();actions.addStretch();actions.addWidget(btn('Vazgeç',self.reject));actions.addWidget(btn('İçerik oluştur',self.submit,True));layout.addLayout(actions)
    def submit(self):
        if not self.name.text().strip():self.error.setText('İçerik adını yaz.');return
        self.accept()

class FolderDialog(QDialog):
    def __init__(self,parent,title):
        super().__init__(parent);self.window=parent;self.title=title;self.snapshot=None;self.setWindowTitle('Sezon klasörü bağla');self.resize(850,580)
        layout=QVBoxLayout(self);layout.setSpacing(14);layout.addWidget(text(title['name']+' · Klasör ekle','section'));row=QHBoxLayout();self.path=QLineEdit();self.path.setPlaceholderText('Video klasörünü seç');row.addWidget(self.path,1);row.addWidget(btn('Klasör seç',self.browse));layout.addLayout(row)
        options=QHBoxLayout();options.addWidget(text('Varsayılan sezon'));self.season=QSpinBox();self.season.setRange(0,999);self.season.setValue(1);options.addWidget(self.season);options.addWidget(text('0 = özel bölümler','muted'));options.addStretch();options.addWidget(btn('Eşleşmeleri önizle',self.preview));layout.addLayout(options)
        self.table=QTableWidget(0,4);self.table.setHorizontalHeaderLabels(['Dosya','Sezon','Bölüm','Okunan ad']);self.table.horizontalHeader().setSectionResizeMode(0,QHeaderView.Stretch);self.table.setEditTriggers(QTableWidget.NoEditTriggers);layout.addWidget(self.table,1)
        self.note=text('S01E02, 1x02 ve bölüm numaraları okunur. Dosya adında sezon yoksa seçtiğin sezon kullanılır. Alt klasörler de taranır.','muted');layout.addWidget(self.note)
        actions=QHBoxLayout();actions.addStretch();actions.addWidget(btn('Vazgeç',self.reject));self.add=btn('Bağla ve tara',self.accept_folder,True);self.add.setEnabled(False);actions.addWidget(self.add);layout.addLayout(actions)
    def browse(self):
        path=QFileDialog.getExistingDirectory(self,'Video klasörü seç',self.path.text())
        if path:self.path.setText(path);self.preview()
    def preview(self):
        path=self.path.text().strip();season=self.season.value()
        if not Path(path).is_dir():self.note.setText('Var olan bir klasör seç.');return
        signature=(path,season);self.add.setEnabled(False);self.note.setText('Dosyalar okunuyor…')
        def done(items):
            if (self.path.text().strip(),self.season.value())!=signature:return
            self.snapshot=signature;self.table.setRowCount(len(items))
            seen=set();duplicates=0
            for r,item in enumerate(items):
                pair=(item['season'],item['number']);duplicates+=int(pair in seen);seen.add(pair)
                for c,v in enumerate([Path(item['path']).name,item['season'],item['number'],item['name']]):self.table.setItem(r,c,QTableWidgetItem(str(v)))
            self.note.setText(f'{len(items)} video bulundu.'+(f' {duplicates} tekrar eden bölüm numarası var; taramada tekrarlar atlanır.' if duplicates else '')+' Dosyalar yerinde kalır. Yeni videolar otomatik taranır.');self.add.setEnabled(True)
        self.window.run(lambda:self.window.lib.preview({'path':path,'season':season}),done)
    def accept_folder(self):
        if self.snapshot!=(self.path.text().strip(),self.season.value()):self.note.setText('Klasör veya sezon değişti; önce yeniden önizle.');return
        try:self.window.lib.add_folder(self.title['id'],self.path.text(),self.season.value());self.accept()
        except Exception as e:self.note.setText(str(e))

class EpisodeDialog(QDialog):
    def __init__(self,parent,episode):
        super().__init__(parent);self.episode=episode;self.setWindowTitle('Bölümü düzenle');self.resize(580,420);layout=QVBoxLayout(self);form=QFormLayout()
        self.name=QLineEdit(episode['name']);self.season=QSpinBox();self.season.setRange(0,999);self.season.setValue(episode['season']);self.number=QSpinBox();self.number.setRange(0,9999);self.number.setValue(episode['number']);self.description=QTextEdit();self.description.setPlainText(episode['description']);form.addRow('Ad',self.name);form.addRow('Sezon',self.season);form.addRow('Bölüm',self.number);form.addRow('Açıklama',self.description);layout.addLayout(form)
        layout.addWidget(text('Elle düzenlenen bölüm metinleri çevrimiçi eşleştirmede korunur.','muted'));self.error=text('');layout.addWidget(self.error);actions=QHBoxLayout();actions.addStretch();actions.addWidget(btn('Vazgeç',self.reject));actions.addWidget(btn('Kaydet',self.submit,True));layout.addLayout(actions)
    def submit(self):
        try:self.parent().lib.update_episode(self.episode['id'],self.season.value(),self.number.value(),self.name.text(),self.description.toPlainText());self.accept()
        except Exception as e:self.error.setText(str(e))

class MetadataDialog(QDialog):
    def __init__(self,window,title):
        super().__init__(window);self.window=window;self.title=title;self.matches=[];self.prepared=None;self.generation=0;self.closed=False;self.setWindowTitle('Dizi bilgilerini eşleştir' if title['kind']=='series' else 'Film bilgilerini eşleştir');self.resize(820,680);self.setMinimumWidth(600);v=QVBoxLayout(self);v.setSpacing(10);v.addWidget(text('Doğru yapımı seç, sonra bilgileri kaydet','section'))
        row=QHBoxLayout();self.query=QLineEdit(title['name']);self.query.setPlaceholderText('Dizi adı, TVmaze bağlantısı veya numarası' if title['kind']=='series' else 'Film adı');self.query.returnPressed.connect(self.search);row.addWidget(self.query,1);self.search_button=btn('Ara',self.search,True);row.addWidget(self.search_button);self.retry_button=btn('Önbelleği yenile',self.refresh_cache);row.addWidget(self.retry_button);v.addLayout(row)
        v.addWidget(text('Türkçe bilinen adları deneyebilirsin. Sonuç yoksa özgün adı veya TVmaze dizi bağlantısını yapıştır.' if title['kind']=='series' else 'Filmler ücretsiz ve anahtarsız iTunes / IMDb kaynaklarından aranır.','muted'))
        self.results=QListWidget();self.results.setWordWrap(True);self.results.setMinimumHeight(110);self.results.currentRowChanged.connect(self.select);v.addWidget(self.results,1)
        self.description=text('Arama yap; aynı adlı animasyon / canlı çekim yapımlarda yıl ve kanalı kontrol et.','muted');self.description.setMaximumHeight(100);v.addWidget(self.description)
        self.summary=text('','muted');v.addWidget(self.summary);self.preview=QTableWidget(0,4);self.preview.setHorizontalHeaderLabels(['Sezon','Bölüm','Kaynak adı','Yerel durum']);self.preview.horizontalHeader().setSectionResizeMode(2,QHeaderView.Stretch);self.preview.setColumnWidth(0,65);self.preview.setColumnWidth(1,65);self.preview.setColumnWidth(3,200);self.preview.setEditTriggers(QTableWidget.NoEditTriggers);self.preview.setMaximumHeight(150);self.preview.hide();v.addWidget(self.preview)
        self.replace_identity=QCheckBox('Mevcut açıklama, yıl, tür ve görselleri kaynakla değiştir');self.replace_episodes=QCheckBox('Elle düzenlenen bölüm metinlerini de kaynakla değiştir');self.refresh_thumbs=QCheckBox('Bölüm küçük resimlerini kaynak görselleriyle yenile');self.replace_episodes.setVisible(title['kind']=='series');self.refresh_thumbs.setVisible(title['kind']=='series');self.replace_episodes.toggled.connect(self.update_preview_status);v.addWidget(self.replace_identity);v.addWidget(self.replace_episodes);v.addWidget(self.refresh_thumbs)
        v.addWidget(text('Varsayılan: mevcut kimlik/görseller ve elle yazılmış bölüm metinleri korunur. TVmaze açıklamaları kaynak dilindedir. Kaydetmeden önce yerel veritabanı yedeği alınır.','muted'))
        row=QHBoxLayout();row.addStretch();row.addWidget(btn('Kapat',self.reject));self.apply=btn('Bilgileri kaydet',self.apply_match,True);self.apply.setEnabled(False);row.addWidget(self.apply);v.addLayout(row);self.finished.connect(self.finish)
    def finish(self,*args):self.closed=True;self.generation+=1
    def busy(self,value):
        self.search_button.setEnabled(not value);self.retry_button.setEnabled(not value);self.query.setEnabled(not value);self.results.setEnabled(not value)
        if value:self.apply.setEnabled(False)
    def refresh_cache(self):
        try:self.window.metadata.clear_cache();self.search()
        except Exception as exc:self.description.setText(str(exc))
    def search(self):
        query=self.query.text().strip()
        if not query:return
        self.generation+=1;token=self.generation;self.prepared=None;self.description.setText('Kaynak aranıyor…');self.summary.setText('');self.preview.hide();self.results.clear();self.busy(True)
        def done(items):
            if self.closed or token!=self.generation:return
            self.busy(False);self.matches=items
            for item in items:
                kind={'Animation':'Animasyon','Scripted':'Canlı çekim / kurmaca','Reality':'Reality','Documentary':'Belgesel'}.get(item.get('type',''),item.get('type',''))
                self.results.addItem(f"{item['name']}  ({item['year'] or 'yıl bilinmiyor'})\n"+' · '.join(x for x in [kind,item.get('network',''),f"#{item['id']}"] if x))
            self.description.setText((self.window.metadata.search_note+' Bir sonuç seç.') if items else 'Sonuç yok. Özgün İngilizce adı veya TVmaze dizi bağlantısını / numarasını dene. Bağlantı sorunu varsa burada ayrıca hata gösterilir.')
        def failed(message):
            if self.closed or token!=self.generation:return
            self.busy(False);self.description.setText(message+' Aynı pencereden yeniden deneyebilirsin.')
        self.window.run(lambda:self.window.metadata.search(query,self.title['kind'],self.title['year']),done,failed)
    def select(self,row):
        self.prepared=None;self.apply.setEnabled(False)
        if not 0<=row<len(self.matches):return
        self.generation+=1;token=self.generation;selected=self.matches[row];self.description.setText('Bölüm eşleşmeleri ve kaynak bilgileri getiriliyor…');self.summary.setText('');self.preview.hide()
        def done(bundle):
            if self.closed or token!=self.generation:return
            self.prepared=bundle;show=bundle['show'];self.description.setText((plain_text(show.get('summary') or show.get('overview') or selected['description']))[:280]);source=selected.get('network','');language=selected.get('language','')
            if selected['source']=='tvmaze':
                self.summary.setText(f"{len(bundle['episodes'])} kaynak bölüm · {bundle['matched']} yerel eşleşme · {bundle['locked']} elle düzenlenmiş · {bundle['unmatched']} eşleşmeyen yerel video.\n"+' · '.join(x for x in [source,language,'Kaynak: TVmaze'] if x))
                local={(e['season'],e['number']):e for e in self.window.lib.episodes(self.title['id'])};self.preview.setRowCount(len(bundle['episodes']))
                for row,ep in enumerate(bundle['episodes']):
                    found=local.get((ep['season'],ep['number']));state=('Elle düzenlendi · korunur' if found['metadata_locked'] else 'Güncellenebilir') if found else 'İleride eklenecek dosya için saklanır'
                    for col,value in enumerate([ep['season'],ep['number'],ep.get('name',''),state]):self.preview.setItem(row,col,QTableWidgetItem(str(value)))
                self.preview.show();self.update_preview_status()
            else:self.summary.setText('Kaynak: '+selected['source'].upper()+' · mevcut kimlik alanları seçimine göre korunur veya değiştirilir.')
            if bundle['warnings']:self.summary.setText(self.summary.text()+'\n'+' '.join(bundle['warnings']))
            self.apply.setEnabled(True)
        def failed(message):
            if self.closed or token!=self.generation:return
            self.description.setText(message+' Sonucu tekrar seçerek yeniden deneyebilirsin.')
        self.window.run(lambda:self.window.metadata.details(self.title['id'],selected),done,failed)
    def update_preview_status(self,*args):
        if not self.prepared:return
        local={(e['season'],e['number']):e for e in self.window.lib.episodes(self.title['id'])}
        for row,ep in enumerate(self.prepared['episodes']):
            found=local.get((ep['season'],ep['number']))
            if found and found['metadata_locked']:self.preview.item(row,3).setText('Kaynakla değiştirilecek' if self.replace_episodes.isChecked() else 'Elle düzenlendi · korunur')
    def apply_match(self):
        if not self.prepared:return
        bundle=self.prepared;selected=bundle['selected'];replace=self.replace_identity.isChecked();episodes=self.replace_episodes.isChecked();thumbs=self.refresh_thumbs.isChecked();self.busy(True);self.description.setText('Bilgiler kaydediliyor; mevcut kütüphane önce yedekleniyor…')
        def done(message):
            if self.closed:return
            self.busy(False);self.apply.setEnabled(False);self.description.setText(message);self.summary.setText('Kaydedildi. Puanlar, notlar ve izleme geçmişi korunur.');self.window.refresh_all();self.window.notice(message)
        def failed(message):
            if self.closed:return
            self.busy(False);self.apply.setEnabled(True);self.description.setText(message+' Yeniden deneyebilirsin.')
        self.window.run(lambda:self.window.metadata.apply(self.title['id'],selected,replace,episodes,thumbs,bundle),done,failed)

class TranslationDialog(QDialog):
    def __init__(self,window,items):
        super().__init__(window);self.items=items;self.setWindowTitle('Türkçe açıklama önizlemesi');self.resize(740,600);layout=QVBoxLayout(self);layout.addWidget(text('Kaydetmeden önce kontrol et','section'));preview=QTextEdit();preview.setReadOnly(True);preview.setPlainText('\n\n'.join(x['name']+'\n'+x['description'] for x in items));layout.addWidget(preview);actions=QHBoxLayout();actions.addStretch();actions.addWidget(btn('Vazgeç',self.reject));actions.addWidget(btn('Açıklamaları kaydet',self.accept,True));layout.addLayout(actions)

class Admin(QWidget):
    def __init__(self,window):
        super().__init__();self.window=window;self.lib=window.lib;self.selected=None;layout=QVBoxLayout(self);layout.setContentsMargins(32,22,32,18);layout.setSpacing(18)
        head=QHBoxLayout();labels=QVBoxLayout();labels.addWidget(text('İçerik yönetimi','heading'));labels.addWidget(text('İçerik bilgilerini, video kaynaklarını ve bölümleri düzenle.','muted'));head.addLayout(labels,1);head.addWidget(btn('İçerik ekle',self.show_add_video,True));head.addWidget(btn('Boş içerik oluştur',window.new_title));layout.addLayout(head)
        split=QSplitter();split.setHandleWidth(16);list_panel=QFrame();list_panel.setObjectName('adminListPanel');list_layout=QVBoxLayout(list_panel);list_layout.setContentsMargins(16,18,16,16);list_layout.setSpacing(14);self.list_count=text('İçerikler','section');list_layout.addWidget(self.list_count);self.search=QLineEdit();self.search.setPlaceholderText('İçerik ara');self.search.setClearButtonEnabled(True);self.search.textChanged.connect(self.filter_titles);list_layout.addWidget(self.search);self.list=QListWidget();list_panel.setMinimumWidth(240);list_panel.setMaximumWidth(340);self.list.currentItemChanged.connect(self.selected_item);self.list.setIconSize(QSize(44,62));list_layout.addWidget(self.list,1);list_layout.addWidget(text('Dosyaların kendi yerinde kalır.','muted'));split.addWidget(list_panel)
        self.episodes_dirty=True;editor=QFrame();editor.setObjectName('adminEditor');editor_layout=QVBoxLayout(editor);editor_layout.setContentsMargins(0,0,0,0);editor_layout.setSpacing(0);hero=QFrame();hero.setObjectName('adminHero');hero_row=QHBoxLayout(hero);hero_row.setContentsMargins(24,18,24,18);hero_row.setSpacing(20);self.hero_poster=text('');self.hero_poster.setFixedSize(64,90);hero_row.addWidget(self.hero_poster);hero_labels=QVBoxLayout();self.hero_kind=text('KÜTÜPHANEN','muted');self.hero_name=text('Bir içerik seç','section');self.hero_meta=text('','muted');hero_labels.addWidget(self.hero_kind);hero_labels.addWidget(self.hero_name);hero_labels.addWidget(self.hero_meta);hero_row.addLayout(hero_labels,1);editor_layout.addWidget(hero);self.tabs=QTabWidget();self.tabs.currentChanged.connect(self.tab_changed);editor_layout.addWidget(self.tabs,1);split.addWidget(editor);split.setStretchFactor(1,1);layout.addWidget(split,1);self.setStyleSheet('QFrame#adminListPanel,QFrame#adminEditor{background:#101112;border:1px solid #292a2d;border-radius:18px;} QFrame#adminHero{background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #202123,stop:1 #111214);border:0;border-radius:18px;} QFrame#adminHero QLabel{background:transparent;} QTextEdit#adminDescription{min-height:90px;} QFrame#adminListPanel QLabel{background:transparent;} QListWidget{background:transparent;border:0;} QListWidget::item{padding:12px 8px;border:1px solid transparent;border-radius:10px;margin:3px 0;} QListWidget::item:selected{background:#242527;border-color:#46474a;}')
        identity=QWidget();v=QVBoxLayout(identity);v.setContentsMargins(22,20,22,20);v.setSpacing(14);form=QFormLayout();form.setSpacing(12)
        self.name=QLineEdit();self.year=QLineEdit();self.genres=QLineEdit();self.desc=QTextEdit();self.desc.setObjectName('adminDescription');self.desc.setMinimumHeight(100);form.addRow('İçerik adı',self.name);form.addRow('Yıl',self.year);form.addRow('Türler',self.genres);form.addRow('Açıklama',self.desc);v.addLayout(form)
        images=QHBoxLayout();self.poster=text('Poster seçilmedi','muted');self.poster.setFixedSize(120,160);self.poster.setAlignment(Qt.AlignCenter);images.addWidget(self.poster);buttons=QVBoxLayout();buttons.addWidget(btn('Poster seç',lambda:self.choose_image('poster')));buttons.addWidget(btn('Vitrin görseli seç',lambda:self.choose_image('backdrop')));buttons.addWidget(btn('Poster / bilgileri bul',self.online));buttons.addStretch();images.addLayout(buttons);images.addStretch();v.addLayout(images);v.addWidget(btn('Değişiklikleri kaydet',self.save_identity,True));v.addStretch();identity_scroll=QScrollArea();identity_scroll.setWidgetResizable(True);identity_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff);identity_scroll.setWidget(identity);self.tabs.addTab(identity_scroll,'Kimlik ve görseller')
        folders=QWidget();v=QVBoxLayout(folders);v.setContentsMargins(20,18,20,18);self.source_heading=text('Sezonları klasörlerle bağla','section');v.addWidget(self.source_heading);self.source_hint=text('','muted');v.addWidget(self.source_hint);self.folder_list=QListWidget();v.addWidget(self.folder_list,1);row=QHBoxLayout();self.attach_source=btn('Klasör bağla',self.add_folder,True);row.addWidget(self.attach_source);row.addWidget(btn('Şimdi tara',lambda:window.scan(self.selected)));row.addWidget(btn('Seçili bağı kaldır',self.remove_folder));v.addLayout(row);self.tabs.addTab(folders,'Sezon klasörleri')
        episodes=QWidget();v=QVBoxLayout(episodes);v.setContentsMargins(20,18,20,18);self.episode_table=QTableWidget(0,5);self.episode_table.setHorizontalHeaderLabels(['Sezon','Bölüm','Ad','Süre','Dosya']);self.episode_table.horizontalHeader().setSectionResizeMode(2,QHeaderView.Stretch);self.episode_table.setSelectionBehavior(QTableWidget.SelectRows);self.episode_table.setEditTriggers(QTableWidget.NoEditTriggers);self.episode_table.doubleClicked.connect(self.edit_episode);v.addWidget(self.episode_table,1);row=QHBoxLayout();row.addWidget(btn('Bölümü düzenle',self.edit_episode));row.addWidget(btn('Küçük resim seç',self.episode_image));row.addStretch();v.addLayout(row);v.addWidget(text('Küçük resimler ilk taramada videodan üretilir. Dosya silinirse kaydı silinmez; erişilemiyor olarak işaretlenir.','muted'));self.tabs.addTab(episodes,'Bölümler')
        online=QWidget();v=QVBoxLayout(online);v.setContentsMargins(24,22,24,22);v.setSpacing(18);v.addWidget(text('Otomatik içerik bilgisi','section'));v.addWidget(text('Önce doğru dizi veya filmi seç. Poster, açıklama ve dizilerin bölüm bilgileri eşleştirilir. Sonradan eklenen bölümlere kayıtlı kaynak metni otomatik uygulanır.','muted'));v.addWidget(btn('İçeriği çevrimiçi eşleştir',self.online,True));self.source=text('','muted');v.addWidget(self.source)
        v.addStretch();online_scroll=QScrollArea();online_scroll.setWidgetResizable(True);online_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff);online_scroll.setWidget(online);self.tabs.addTab(online_scroll,'Bilgi eşleştirme')
        foot=QHBoxLayout();foot.addWidget(text('Yönetimden kaldırmak video dosyalarını silmez.','muted'));foot.addStretch();foot.addWidget(btn('İçeriği kütüphaneden kaldır',self.remove_title));layout.addLayout(foot);self.refresh()
    def show_add_video(self):
        dialog=AddVideoDialog(self.window)
        if dialog.exec():
            self.window.show_admin(dialog.title_id);self.window.ensure_soundtracks();self.window.scan(dialog.title_id)
    def filter_titles(self,query):
        query=query.casefold().replace('ı','i').replace('i̇','i')
        for row in range(self.list.count()):
            item=self.list.item(row);item.setHidden(query not in item.text().casefold().replace('ı','i').replace('i̇','i'))
    def refresh(self,select=None):
        target=select or self.selected;self.list.blockSignals(True);self.list.clear()
        for title in self.lib.titles():
            item=QListWidgetItem(title['name']+'\n'+('Dizi' if title['kind']=='series' else 'Film')+f" · {title['episodes']} video");item.setData(Qt.UserRole,title['id']);item.setSizeHint(QSize(180,82));item.setToolTip(title['name']);item.setIcon(QIcon(title['poster']));self.list.addItem(item)
            if title['id']==target:self.list.setCurrentItem(item)
        self.list_count.setText(f'İçerikler · {self.list.count()}');self.filter_titles(self.search.text());self.list.blockSignals(False)
        if not self.list.currentItem() and self.list.count():self.list.setCurrentRow(0)
        else:self.selected_item(self.list.currentItem(),None)
    def selected_item(self,item,old):
        self.selected=item.data(Qt.UserRole) if item else None;self.tabs.setEnabled(bool(self.selected))
        if not self.selected:
            self.hero_name.setText('Bir içerik seç');self.hero_kind.setText('KÜTÜPHANEN');self.hero_meta.setText('Yeni içerik ekleyerek başlayabilirsin.');self.hero_poster.clear();return
        title=self.lib.title(self.selected);self.hero_kind.setText(('DİZİ' if title['kind']=='series' else 'FİLM')+(' · '+title['year'] if title['year'] else ''));self.hero_name.setText(title['name']);self.hero_meta.setText(title['genres'] or 'Kütüphanede');hero_pix=QPixmap(title['poster']);self.hero_poster.setPixmap(hero_pix.scaled(64,90,Qt.KeepAspectRatio,Qt.SmoothTransformation));self.name.setText(title['name']);self.year.setText(title['year']);self.genres.setText(title['genres']);self.desc.setPlainText(title['description']);pix=QPixmap(title['poster'])
        if pix.isNull():self.poster.setPixmap(QPixmap());self.poster.setText('Poster seçilmedi')
        else:self.poster.setPixmap(pix.scaled(120,160,Qt.KeepAspectRatio,Qt.SmoothTransformation))
        movie=title['kind']=='movie';self.tabs.setTabText(1,'Video kaynağı' if movie else 'Sezon klasörleri');self.tabs.setTabVisible(2,not movie);self.source_heading.setText('Tek video kaynağı' if movie else 'Sezonları klasörlerle bağla');self.source_hint.setText('Bu film için yalnızca bir video dosyası seç. Aynı klasördeki diğer videolar eklenmez.' if movie else 'Farklı sezon klasörleri bağlayabilirsin. Yeni videolar otomatik taranır.');self.attach_source.setText('Video seç / değiştir' if movie else 'Klasör bağla');self.folder_list.clear()
        for folder in self.lib.folders(self.selected):
            item=QListWidgetItem(folder['path'] if movie else f"Sezon {folder['season']}\n{folder['path']}");item.setData(Qt.UserRole,folder['id']);self.folder_list.addItem(item)
        self.episodes_dirty=True
        if self.tabs.currentIndex()==2:self.populate_episodes()
        self.source.setText((title['source'].upper()+' · '+title['source_url']) if title['source'] else 'Henüz çevrimiçi bir kaynak seçilmedi.')
    def tab_changed(self,index):
        if index==2 and hasattr(self,'episode_table') and self.selected and self.episodes_dirty:self.populate_episodes()
    def populate_episodes(self):
        episodes=self.lib.episodes(self.selected);table=self.episode_table;table.setUpdatesEnabled(False);table.blockSignals(True)
        try:
            table.clearContents();table.setRowCount(len(episodes))
            for row,e in enumerate(episodes):
                for c,value in enumerate([e['season'],e['number'],e['name'],clock(e['duration']),Path(e['path']).name+(' · bulunamadı' if not e['available'] else '')]):
                    cell=QTableWidgetItem(str(value));cell.setData(Qt.UserRole,e['id']);table.setItem(row,c,cell)
            self.episodes_dirty=False
        finally:table.blockSignals(False);table.setUpdatesEnabled(True)
    def save_identity(self):
        if not self.selected:return
        try:self.lib.update_title(self.selected,name=self.name.text(),year=self.year.text(),genres=self.genres.text(),description=self.desc.toPlainText());self.window.refresh_all();self.window.notice('İçerik bilgileri kaydedildi.')
        except Exception as e:self.window.notice(str(e))
    def choose_image(self,field):
        if not self.selected:return
        path,_=QFileDialog.getOpenFileName(self,'Görsel seç','','Görsel (*.png *.jpg *.jpeg *.webp *.bmp)')
        if not path:return
        title_id=self.selected
        def prepare():
            image=QImage(path)
            if image.isNull():raise ValueError('Görsel okunamadı.')
            if max(image.width(),image.height())>4096:image=image.scaled(4096,4096,Qt.KeepAspectRatio,Qt.SmoothTransformation)
            destination=self.lib.cache/(uuid.uuid4().hex+'.jpg')
            if not image.save(str(destination),'JPG',95):raise ValueError('Görsel kaydedilemedi. Diskteki boş alanı kontrol et.')
            return str(destination)
        def saved(destination):self.lib.update_title(title_id,**{field:destination});self.window.refresh_all();self.window.notice('Görsel kaydedildi.')
        self.window.run(prepare,saved)
    def add_folder(self):
        if self.selected and self.lib.title(self.selected)['kind']=='movie':
            path,_=QFileDialog.getOpenFileName(self,'Film videosunu seç','','Video (*.mp4 *.mkv *.avi *.mov *.m4v *.webm *.wmv *.ts *.m2ts *.mpeg *.mpg)')
            if path:
                title_id=self.selected
                def attach():
                    self.lib.set_movie_source(title_id,path);return self.lib.scan(title_id,force=True)
                self.window.run(attach,lambda _: (self.window.refresh_all(),self.window.notice('Filmin tek video kaynağı kaydedildi.')))
            return
        if self.selected and FolderDialog(self.window,self.lib.title(self.selected)).exec():self.window.scan(self.selected);self.refresh()
    def remove_folder(self):
        item=self.folder_list.currentItem()
        if item and QMessageBox.question(self,'Klasör bağı kaldırılsın mı?','Bu klasördeki videolar yalnızca kütüphaneden kaldırılır. Dosyaların korunur.')==QMessageBox.Yes:self.lib.remove_folder(item.data(Qt.UserRole));self.window.refresh_all()
    def episode_id(self):
        row=self.episode_table.currentRow();return self.episode_table.item(row,0).data(Qt.UserRole) if row>=0 and self.episode_table.item(row,0) else None
    def edit_episode(self):
        id=self.episode_id()
        if id and EpisodeDialog(self.window,self.lib.episode(id)).exec():self.window.refresh_all()
    def episode_image(self):
        id=self.episode_id()
        if not id:return
        path,_=QFileDialog.getOpenFileName(self,'Bölüm küçük resmi seç','','Görsel (*.png *.jpg *.jpeg *.webp)')
        if path:
            image=QImage(path)
            if image.isNull():self.window.notice('Görsel okunamadı.');return
            dest=self.lib.cache/(uuid.uuid4().hex+'.jpg');image.save(str(dest),'JPG');self.lib.execute('UPDATE episodes SET thumb=? WHERE id=?',(str(dest),id));self.window.refresh_all()
    def online(self):
        if self.selected:MetadataDialog(self.window,self.lib.title(self.selected)).exec()

    def remove_title(self):
        if self.selected and QMessageBox.question(self,'Kütüphaneden kaldırılsın mı?','Posterler, bu içeriğin kütüphane kaydı ve izleme geçmişi kaldırılır. Video dosyaları silinmez.')==QMessageBox.Yes:
            self.lib.remove_title(self.selected);self.selected=None;self.window.refresh_all()
