"""LumaShelf: local SQLite library, folder scans, thumbnails, and watch history."""
from __future__ import annotations
import os, re, sys, json, sqlite3, threading, time, hashlib, subprocess, shutil, html
from pathlib import Path
from contextlib import contextmanager
from personal import PersonalLibrary
from movies import MovieSources

VIDEO_EXT={'.mp4','.mkv','.avi','.mov','.m4v','.webm','.wmv','.ts','.m2ts','.mpeg','.mpg'}
FLAGS=(subprocess.CREATE_NO_WINDOW|subprocess.BELOW_NORMAL_PRIORITY_CLASS) if os.name=='nt' else 0

def plain(value):
    return html.unescape(re.sub('<[^>]+>','',str(value or ''))).strip()

def natural(value):return [int(p) if p.isdigit() else p.casefold() for p in re.split(r'(\d+)',str(value))]

def identify(path, default_season=1, fallback=1):
    stem=Path(path).stem
    patterns=[r'(?i)(?<![a-z0-9])s(\d{1,2})[ ._-]*e(\d{1,3})',r'(?i)\b(\d{1,2})x(\d{1,3})\b',r'(?i)(\d{1,2})\s*\.?\s*sezon.*?(\d{1,3})\s*\.?\s*b[öo]l[üu]m']
    found=next((m for p in patterns if (m:=re.search(p,stem))),None)
    season=int(found[1]) if found else default_season
    if not found:
        for parent in reversed(Path(path).parts[:-1]):
            m=re.search(r'(?i)(?:season|sezon)[ ._-]*(\d{1,2})|\b(\d{1,2})\s*\.?\s*sezon',parent)
            if m:
                season=int(m[1] or m[2]);break
    episode=int(found[2]) if found else None
    if episode is None:
        m=re.search(r'(?i)(?:episode|b[öo]l[üu]m|ep)[ ._-]*(\d{1,3})|(?:^|\s)(\d{1,3})\s*\.?\s*b[öo]l[üu]m|^(\d{1,3})(?:[ ._-]|$)',stem)
        episode=int(next(g for g in m.groups() if g is not None)) if m else fallback
    name=stem[found.end():] if found else stem
    name=re.sub(r'(?i)\b(2160p|1080p|720p|480p|webrip|web-dl|bluray|hdtv|x264|x265|h264|h265|hevc|aac|dts)\b.*','',name)
    name=re.sub(r'[._]+',' ',name).strip(' -[]')
    return season,episode,name or f'Bölüm {episode}'

def media_bin(name):
    root=Path(getattr(sys,'_MEIPASS',Path(__file__).parent))
    p=root/'bin'/(name+'.exe')
    return str(p) if p.exists() else shutil.which(name)

def probe(path):
    exe=media_bin('ffprobe')
    if not exe:return 0
    try:
        r=subprocess.run([exe,'-v','error','-show_entries','format=duration','-of','json',str(path)],capture_output=True,text=True,timeout=20,creationflags=FLAGS)
        return max(0,float(json.loads(r.stdout).get('format',{}).get('duration',0)))
    except (OSError,ValueError,subprocess.TimeoutExpired):return 0

def thumbnail(path,target,duration):
    exe=media_bin('ffmpeg');target=Path(target)
    if not exe:return ''
    target.parent.mkdir(parents=True,exist_ok=True)
    try:
        # Broadcast streams often declare limited-range YUV. JPEG requires full
        # range; make the conversion explicit for strict FFmpeg MJPEG encoders.
        base=[exe,'-hide_banner','-loglevel','error','-threads','1','-filter_threads','1']
        output=['-i',str(path),'-frames:v','1','-vf','scale=640:-2:out_range=full','-pix_fmt','yuvj420p','-q:v','3','-update','1','-y',str(target)]
        # Short transport streams may have no keyframe after an input seek.
        # FFmpeg can report success yet emit an empty image; retry from start.
        for seek in (['-ss',str(min(90,max(0,duration*.12)))],[]):
            r=subprocess.run(base+seek+output,capture_output=True,timeout=30,creationflags=FLAGS)
            if r.returncode==0 and target.is_file() and target.stat().st_size>0:return str(target)
        return ''
    except (OSError,subprocess.TimeoutExpired):return ''

class Library(PersonalLibrary,MovieSources):
    def __init__(self,state):
        self.state=Path(state).resolve();self.state.mkdir(parents=True,exist_ok=True)
        self.cache=self.state/'cache';self.cache.mkdir(exist_ok=True)
        self.lock=threading.RLock();self.scan_lock=threading.Lock()
        self.db=sqlite3.connect(self.state/'library.sqlite',check_same_thread=False)
        self.db.row_factory=sqlite3.Row
        self.db.execute('PRAGMA foreign_keys=ON');self.db.execute('PRAGMA journal_mode=WAL')
        self.db.executescript('''
        CREATE TABLE IF NOT EXISTS titles(id INTEGER PRIMARY KEY,name TEXT NOT NULL,kind TEXT NOT NULL DEFAULT 'series',description TEXT DEFAULT '',poster TEXT DEFAULT '',backdrop TEXT DEFAULT '',year TEXT DEFAULT '',genres TEXT DEFAULT '',favorite INTEGER DEFAULT 0,source TEXT DEFAULT '',remote_id INTEGER,source_url TEXT DEFAULT '',created REAL);
        CREATE TABLE IF NOT EXISTS folders(id INTEGER PRIMARY KEY,title_id INTEGER NOT NULL REFERENCES titles(id) ON DELETE CASCADE,path TEXT NOT NULL,season INTEGER NOT NULL DEFAULT 1,watch INTEGER DEFAULT 1,UNIQUE(title_id,path));
        CREATE TABLE IF NOT EXISTS episodes(id INTEGER PRIMARY KEY,title_id INTEGER NOT NULL REFERENCES titles(id) ON DELETE CASCADE,folder_id INTEGER NOT NULL REFERENCES folders(id) ON DELETE CASCADE,path TEXT NOT NULL UNIQUE,path_key TEXT NOT NULL UNIQUE,season INTEGER DEFAULT 1,number INTEGER DEFAULT 1,name TEXT DEFAULT '',description TEXT DEFAULT '',thumb TEXT DEFAULT '',size INTEGER DEFAULT 0,mtime REAL DEFAULT 0,duration REAL DEFAULT 0,position REAL DEFAULT 0,watched INTEGER DEFAULT 0,available INTEGER DEFAULT 1,updated REAL,metadata_locked INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS episode_metadata(title_id INTEGER NOT NULL REFERENCES titles(id) ON DELETE CASCADE,season INTEGER,number INTEGER,name TEXT,description TEXT,image TEXT,PRIMARY KEY(title_id,season,number));
        CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT);
        CREATE TABLE IF NOT EXISTS localized_metadata(title_id INTEGER NOT NULL REFERENCES titles(id) ON DELETE CASCADE,season INTEGER NOT NULL,number INTEGER NOT NULL,name TEXT NOT NULL,description TEXT NOT NULL,source_name TEXT NOT NULL,source_description TEXT NOT NULL,source_hash TEXT NOT NULL,engine TEXT NOT NULL,created REAL NOT NULL,PRIMARY KEY(title_id,season,number));
        ''');self.db.commit()
        self.init_personal();self.normalize_movie_sources()
        # Keep cached art valid when the portable application folder is moved.
        for table,fields in [('titles',('poster','backdrop')),('episodes',('thumb',))]:
            for field in fields:
                for row in self.db.execute(f'SELECT id,{field} AS artwork FROM {table} WHERE {field}<>?',('',)).fetchall():
                    old=Path(row['artwork']);new=self.cache/old.name
                    if old.parent.name=='cache' and new.is_file() and str(new)!=str(old):self.db.execute(f'UPDATE {table} SET {field}=? WHERE id=?',(str(new),row['id']))
        self.db.commit()
    def rows(self,sql,args=()):
        with self.lock:return [dict(r) for r in self.db.execute(sql,args).fetchall()]
    def one(self,sql,args=()):
        rows=self.rows(sql,args);return rows[0] if rows else None
    def execute(self,sql,args=()):
        with self.lock:
            cur=self.db.execute(sql,args);self.db.commit();return cur.lastrowid
    def setting(self,key,default=''):
        row=self.one('SELECT value FROM settings WHERE key=?',(key,));return row['value'] if row else default
    def set_setting(self,key,value):self.execute('INSERT INTO settings VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',(key,str(value)))
    def create_title(self,name,kind='series'):
        if not name.strip():raise ValueError('İçeriğin adını yaz.')
        if kind not in ('series','movie'):raise ValueError('Geçersiz içerik türü.')
        return self.execute('INSERT INTO titles(name,kind,created) VALUES(?,?,?)',(name.strip(),kind,time.time()))
    def update_title(self,id,**values):
        allowed={'name','description','poster','backdrop','year','genres','favorite','source','remote_id','source_url','music_query'}
        if not values or not set(values)<=allowed:raise ValueError('Geçersiz alan.')
        if 'name' in values and not values['name'].strip():raise ValueError('İçerik adı boş olamaz.')
        self.execute('UPDATE titles SET '+','.join(k+'=?' for k in values)+' WHERE id=?',(*values.values(),id))
    def titles(self):
        return self.rows('''SELECT t.*,COUNT(e.id) AS episodes,SUM(CASE WHEN e.available=1 THEN 1 ELSE 0 END) AS available_count FROM titles t LEFT JOIN episodes e ON e.title_id=t.id GROUP BY t.id ORDER BY t.created DESC,t.id DESC''')
    def ordered_movies(self, movies):
        try:
            stored = json.loads(self.setting('movie_order', '[]'))
        except (TypeError, ValueError):
            stored = []
        if not isinstance(stored, list):
            return movies
        positions = {id: index for index, id in enumerate(stored) if type(id) is int}
        return sorted(movies, key=lambda movie: positions.get(movie['id'], len(stored)))

    def move_movie(self, source, target, after=False):
        with self.lock:
            movies = self.rows("SELECT id FROM titles WHERE kind='movie' ORDER BY created DESC,id DESC")
            ids = [movie['id'] for movie in self.ordered_movies(movies)]
            if source == target or source not in ids or target not in ids:
                return False
            old = ids.copy()
            ids.remove(source)
            ids.insert(ids.index(target) + int(after), source)
            if ids == old:
                return False
            self.set_setting('movie_order', json.dumps(ids))
            return True
    def title(self,id):return self.one('SELECT * FROM titles WHERE id=?',(id,))
    def folders(self,id=None):return self.rows('SELECT f.*,t.name,t.kind FROM folders f JOIN titles t ON t.id=f.title_id'+(' WHERE title_id=?' if id is not None else '')+' ORDER BY f.id',(id,) if id is not None else ())
    def add_folder(self,title_id,path,season=1):
        if (self.title(title_id) or {}).get('kind')=='movie':raise ValueError('Film için klasör yerine tek video dosyası seç.')
        path=Path(path).resolve()
        if not path.is_dir():raise ValueError('Var olan bir klasör seç.')
        if not 0<=int(season)<=999:raise ValueError('Sezon 0–999 arasında olmalı.')
        key=str(path)
        with self.lock:
            for row in self.folders():
                a=Path(row['path']).resolve()
                normalized_a=Path(os.path.normcase(str(a)));normalized_b=Path(os.path.normcase(key))
                if normalized_a==normalized_b and row['title_id']==title_id:
                    if row['season']!=int(season):self.execute('UPDATE episodes SET mtime=-1 WHERE folder_id=?',(row['id'],))
                    self.execute('UPDATE folders SET season=? WHERE id=?',(int(season),row['id']))
                    return row['id']
                if normalized_a==normalized_b or normalized_a in normalized_b.parents or normalized_b in normalized_a.parents:
                    raise ValueError('Bu klasör zaten bağlı bir klasörle örtüşüyor. Aynı dosyaları iki kez eklememek için ayrı sezon klasörleri seç.')
            previous=self.one('SELECT id,season FROM folders WHERE title_id=? AND path=?',(title_id,key))
            if previous and previous['season']!=int(season):self.execute('UPDATE episodes SET mtime=-1 WHERE folder_id=?',(previous['id'],))
            self.execute('INSERT INTO folders(title_id,path,season) VALUES(?,?,?) ON CONFLICT(title_id,path) DO UPDATE SET season=excluded.season',(title_id,key,int(season)))
            return self.one('SELECT id FROM folders WHERE title_id=? AND path=?',(title_id,key))['id']
    def episodes(self,id,season=None):
        return self.rows('SELECT * FROM episodes WHERE title_id=?'+(' AND season=?' if season is not None else '')+' ORDER BY season,number,path',(id,season) if season is not None else (id,))
    def episode(self,id):return self.one('SELECT e.*,t.name AS series_name,t.kind FROM episodes e JOIN titles t ON t.id=e.title_id WHERE e.id=?',(id,))
    def continue_watching(self):
        return self.rows('''SELECT e.*,t.name AS series_name,t.poster,t.kind FROM episodes e JOIN titles t ON t.id=e.title_id WHERE e.position>0 AND e.watched=0 AND e.available=1 ORDER BY e.updated DESC LIMIT 20''')
    def save_progress(self,id,position,duration,finished=False,run_id=None):
        self.record_progress(id,position,duration,finished,run_id)
    def mark(self,id,watched):self.mark_watched(id,watched)
    def neighbor(self,episode_id,delta=1):
        ep=self.episode(episode_id)
        if not ep:return None
        items=[e for e in self.episodes(ep['title_id']) if e['available']]
        for i,item in enumerate(items):
            if item['id']==episode_id:return items[i+delta] if 0<=i+delta<len(items) else None
    def preview(self,folder):
        root=Path(folder['path'])
        single=folder.get('kind')=='movie'
        if single:
            if not root.is_file():return []
            paths=[root]
        else:
            if not root.is_dir():return []
            paths=sorted((p for p in root.rglob('*') if p.suffix.lower() in VIDEO_EXT and p.is_file()),key=lambda p:natural(p.relative_to(root)))
        result=[]
        assigned={};used={}
        if not single:
            for p in paths:
                season,number,name=identify(p,folder['season'],0)
                assigned[str(p)]=(season,number,name)
                if number:used.setdefault(season,set()).add(number)
            for p in paths:
                season,number,name=assigned[str(p)]
                if not number:
                    previous=self.one('SELECT season,number FROM episodes WHERE path_key=?',(os.path.normcase(str(p.resolve())),))
                    number=previous['number'] if previous and previous['season']==season and previous['number'] not in used.setdefault(season,set()) else 1
                    while number in used.setdefault(season,set()):number+=1
                    used[season].add(number);assigned[str(p)]=(season,number,p.stem)
        for i,p in enumerate(paths):
            try:
                p.resolve().relative_to(root.parent.resolve() if single else root.resolve());st=p.stat()
            except (OSError,ValueError):continue
            season,number,name=(0,1,folder.get('name') or p.stem) if single else assigned[str(p)]
            result.append({'path':str(p.resolve()),'path_key':os.path.normcase(str(p.resolve())),'season':season,'number':number,'name':name,'size':st.st_size,'mtime':st.st_mtime})
        return result
    def scan(self,title_id=None,progress=None,force=False,should_yield=None):
        if not self.scan_lock.acquire(blocking=False):return {'added':0,'updated':0,'missing':0,'busy':True,'warnings':[]}
        stats={'added':0,'updated':0,'missing':0,'warnings':[]}
        try:
            for folder in self.folders(title_id):
                if should_yield and should_yield():stats['deferred']=True;return stats
                root=Path(folder['path']);single=folder['kind']=='movie'
                if single and root.is_dir():
                    stats['warnings'].append('Film için tek video kaynağı seç: '+folder['name']);continue
                if single and not root.is_file():
                    if root.parent.is_dir():
                        for old in self.rows('SELECT id FROM episodes WHERE folder_id=? AND available=1',(folder['id'],)):
                            self.execute('UPDATE episodes SET available=0 WHERE id=?',(old['id'],));stats['missing']+=1
                    stats['warnings'].append('Film dosyasına erişilemiyor: '+str(root));continue
                if not single and not root.is_dir():
                    stats['warnings'].append('Klasör bulunamadı: '+str(root));continue # Offline drives do not erase a library.
                candidates=self.preview(folder);seen=set()
                for item in candidates:
                    if should_yield and should_yield():stats['deferred']=True;return stats
                    seen.add(item['path_key'])
                    old=self.one('SELECT * FROM episodes WHERE path_key=?',(item['path_key'],))
                    # Skip files still being copied. Existing library entries remain visible.
                    if not force and time.time()-item['mtime']<3:continue
                    if old and old['size']==item['size'] and old['mtime']==item['mtime']:
                        if not old['available']:self.execute('UPDATE episodes SET available=1 WHERE id=?',(old['id'],))
                        continue
                    if not old and not single:
                        conflict=self.one('SELECT * FROM episodes WHERE title_id=? AND season=? AND number=? ORDER BY available DESC,id LIMIT 1',(folder['title_id'],item['season'],item['number']))
                        if conflict:
                            if Path(conflict['path']).is_file():
                                stats['warnings'].append(f"Tekrar atlandı: S{item['season']:02} B{item['number']:02} · {Path(item['path']).name}");continue
                            # A renamed/moved file retains its diary, ratings and watch history.
                            old=conflict
                            self.execute('UPDATE episodes SET path=?,path_key=?,folder_id=? WHERE id=?',(item['path'],item['path_key'],folder['id'],old['id']))
                    if progress:progress(Path(item['path']).name)
                    duration=probe(item['path']);key=hashlib.sha256(f"{item['path_key']}:{item['size']}:{item['mtime']}".encode()).hexdigest()[:24]
                    thumb=thumbnail(item['path'],self.cache/(key+'.jpg'),duration)
                    metadata=self.one('SELECT * FROM episode_metadata WHERE title_id=? AND season=? AND number=?',(folder['title_id'],item['season'],item['number']))
                    localized=self.one('SELECT * FROM localized_metadata WHERE title_id=? AND season=? AND number=? AND source_name=? AND source_description=?',(folder['title_id'],item['season'],item['number'],metadata['name'],metadata['description'])) if metadata else None
                    description=localized['description'] if localized else metadata['description'] if metadata else ''
                    name=localized['name'] if localized else metadata['name'] if metadata and metadata['name'] else item['name']
                    if old:
                        self.execute('UPDATE episodes SET size=?,mtime=?,duration=?,thumb=?,available=1 WHERE id=?',(item['size'],item['mtime'],duration,thumb or old['thumb'],old['id']))
                        if not old['metadata_locked']:self.execute('UPDATE episodes SET season=?,number=?,name=?,description=? WHERE id=?',(item['season'],item['number'],name,description,old['id']))
                        if localized and not old['metadata_locked']:self.execute('UPDATE episodes SET metadata_locked=1 WHERE id=?',(old['id'],))
                        stats['updated']+=1
                    else:
                        new_id=self.execute('INSERT INTO episodes(title_id,folder_id,path,path_key,season,number,name,description,thumb,size,mtime,duration,updated) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',(folder['title_id'],folder['id'],item['path'],item['path_key'],item['season'],item['number'],name,description,thumb,item['size'],item['mtime'],duration,time.time()));stats['added']+=1
                        if localized:self.execute('UPDATE episodes SET metadata_locked=1 WHERE id=?',(new_id,))
                for old in self.rows('SELECT id,path_key,available FROM episodes WHERE folder_id=?',(folder['id'],)):
                    if old['path_key'] not in seen and old['available']:
                        self.execute('UPDATE episodes SET available=0 WHERE id=?',(old['id'],));stats['missing']+=1
            return stats
        finally:self.scan_lock.release()
    def update_episode(self,id,season,number,name,description):
        if season<0 or number<0 or not name.strip():raise ValueError('Bölüm adı ve numaralarını kontrol et.')
        self.execute('UPDATE episodes SET season=?,number=?,name=?,description=?,metadata_locked=1 WHERE id=?',(season,number,name.strip(),description.strip(),id))
    def remove_title(self,id):self.execute('DELETE FROM titles WHERE id=?',(id,))
    def remove_folder(self,id):self.execute('DELETE FROM folders WHERE id=?',(id,))
    def close(self):
        with self.lock:self.db.close()
