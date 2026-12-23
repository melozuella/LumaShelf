"""Additive personal-library schema and watch statistics for LumaShelf 0.2."""
import time,uuid,math
from pathlib import Path

class PersonalLibrary:
    def init_personal(self):
        with self.lock:
            for table,columns in {
                'titles':{'rating':'REAL','completed_runs':'INTEGER NOT NULL DEFAULT 0','music_query':"TEXT NOT NULL DEFAULT ''"},
                'episodes':{'rating':'REAL','note':"TEXT NOT NULL DEFAULT ''",'favorite':'INTEGER NOT NULL DEFAULT 0','play_count':'INTEGER NOT NULL DEFAULT 0','active_run':"TEXT NOT NULL DEFAULT ''",'counted_run':"TEXT NOT NULL DEFAULT ''",'watch_seconds':'REAL NOT NULL DEFAULT 0'}
            }.items():
                present={r[1] for r in self.db.execute('PRAGMA table_info('+table+')')}
                for name,kind in columns.items():
                    if name not in present:self.db.execute(f'ALTER TABLE {table} ADD COLUMN {name} {kind}')
            self.db.executescript('''
            CREATE TABLE IF NOT EXISTS collections(id INTEGER PRIMARY KEY,name TEXT NOT NULL,description TEXT NOT NULL DEFAULT '',poster TEXT NOT NULL DEFAULT '',backdrop TEXT NOT NULL DEFAULT '',created REAL NOT NULL);
            CREATE TABLE IF NOT EXISTS collection_titles(collection_id INTEGER NOT NULL REFERENCES collections(id) ON DELETE CASCADE,title_id INTEGER NOT NULL REFERENCES titles(id) ON DELETE CASCADE,PRIMARY KEY(collection_id,title_id));
            CREATE TABLE IF NOT EXISTS soundtracks(id INTEGER PRIMARY KEY,title_id INTEGER NOT NULL REFERENCES titles(id) ON DELETE CASCADE,track_key TEXT NOT NULL,name TEXT NOT NULL,artist TEXT NOT NULL DEFAULT '',album TEXT NOT NULL DEFAULT '',youtube_url TEXT NOT NULL DEFAULT '',spotify_url TEXT NOT NULL DEFAULT '',source_url TEXT NOT NULL DEFAULT '',source TEXT NOT NULL DEFAULT '',duration REAL NOT NULL DEFAULT 0,UNIQUE(title_id,track_key));
            CREATE TABLE IF NOT EXISTS soundtrack_scan(title_id INTEGER PRIMARY KEY REFERENCES titles(id) ON DELETE CASCADE,query TEXT NOT NULL DEFAULT '',checked REAL NOT NULL DEFAULT 0,status TEXT NOT NULL DEFAULT '',message TEXT NOT NULL DEFAULT '');
            CREATE TABLE IF NOT EXISTS music_cues(id INTEGER PRIMARY KEY,track_id INTEGER NOT NULL REFERENCES soundtracks(id) ON DELETE CASCADE,episode_id INTEGER NOT NULL REFERENCES episodes(id) ON DELETE CASCADE,seconds REAL NOT NULL,source_url TEXT NOT NULL,evidence TEXT NOT NULL,verified INTEGER NOT NULL DEFAULT 0,UNIQUE(track_id,episode_id,seconds,source_url));
            ''')
            schema=self.db.execute("SELECT value FROM settings WHERE key='personal_schema'").fetchone()
            if not schema:
                self.db.execute('UPDATE episodes SET play_count=1 WHERE watched=1 AND play_count=0');self.db.execute('UPDATE episodes SET watch_seconds=position WHERE watched=0 AND position>0')
                self.db.execute("INSERT INTO settings(key,value) VALUES('personal_schema','2')")
            for title in self.db.execute('SELECT id FROM titles').fetchall():self._update_runs(title[0])
            for table,field in [('collections','poster'),('collections','backdrop')]:
                for row in self.db.execute(f'SELECT id,{field} FROM {table} WHERE {field}<>?',('',)).fetchall():
                    old=Path(row[1]);new=self.cache/old.name
                    if old.parent.name=='cache' and new.is_file() and str(new)!=str(old):self.db.execute(f'UPDATE {table} SET {field}=? WHERE id=?',(str(new),row[0]))
            avatar=self.db.execute("SELECT value FROM settings WHERE key='profile_avatar'").fetchone()
            if avatar:
                old=Path(avatar[0]);new=self.cache/old.name
                if old.parent.name=='cache' and new.is_file():self.db.execute("UPDATE settings SET value=? WHERE key='profile_avatar'",(str(new),))
            self.db.commit()
    def set_rating(self,kind,id,value):
        if kind not in ('title','episode'):raise ValueError('Geçersiz puan türü.')
        value=0 if value is None else float(value)
        if not math.isfinite(value) or not 0<=value<=5 or abs(value*2-round(value*2))>1e-8:raise ValueError('Puan 0,5 adımlarla 0–5 arasında olmalı.')
        self.execute('UPDATE '+('titles' if kind=='title' else 'episodes')+' SET rating=? WHERE id=?',(None if value==0 else value,id))
    def save_note(self,id,note):self.execute('UPDATE episodes SET note=? WHERE id=?',(str(note)[:1000],id))
    def set_episode_favorite(self,id,favorite):self.execute('UPDATE episodes SET favorite=? WHERE id=?',(int(bool(favorite)),id))
    def favorite_episodes(self):return self.rows('SELECT e.*,t.name AS series_name,t.poster FROM episodes e JOIN titles t ON t.id=e.title_id WHERE e.favorite=1 ORDER BY e.updated DESC')
    def five_star_episodes(self):return self.rows('SELECT e.*,t.name AS series_name,t.poster FROM episodes e JOIN titles t ON t.id=e.title_id WHERE e.rating=5 ORDER BY t.name,e.season,e.number')
    def collections(self):return [self.collection_art(c) for c in self.rows('SELECT c.*,COUNT(ct.title_id) AS item_count FROM collections c LEFT JOIN collection_titles ct ON ct.collection_id=c.id GROUP BY c.id ORDER BY c.created DESC')]
    def collection(self,id):return self.collection_art(self.one('SELECT * FROM collections WHERE id=?',(id,)))
    def collection_art(self,item):
        if not item:return item
        item=dict(item)
        for field in ('poster','backdrop'):
            if not item[field]:
                source=self.one('SELECT t.'+field+' AS art FROM titles t JOIN collection_titles ct ON ct.title_id=t.id WHERE ct.collection_id=? AND t.'+field+"<>'' ORDER BY t.created,t.id LIMIT 1",(item['id'],))
                item[field]=source['art'] if source else ''
        return item
    def collection_items(self,id):return self.rows('SELECT t.* FROM titles t JOIN collection_titles ct ON ct.title_id=t.id WHERE ct.collection_id=? ORDER BY t.created,t.name',(id,))
    def save_collection(self,name,description='',poster='',backdrop='',members=(),id=None):
        if not name.strip():raise ValueError('Koleksiyon adını yaz.')
        with self.lock:
            try:
                if id is None:id=self.db.execute('INSERT INTO collections(name,description,poster,backdrop,created) VALUES(?,?,?,?,?)',(name.strip(),description,poster,backdrop,time.time())).lastrowid
                else:self.db.execute('UPDATE collections SET name=?,description=?,poster=?,backdrop=? WHERE id=?',(name.strip(),description,poster,backdrop,id))
                self.db.execute('DELETE FROM collection_titles WHERE collection_id=?',(id,))
                self.db.executemany('INSERT INTO collection_titles VALUES(?,?)',[(id,int(t)) for t in set(members)]);self.db.commit();return id
            except Exception:self.db.rollback();raise
    def remove_collection(self,id):self.execute('DELETE FROM collections WHERE id=?',(id,))
    def _update_runs(self,title_id):
        row=self.db.execute('SELECT COUNT(*),MIN(play_count) FROM episodes WHERE title_id=?',(title_id,)).fetchone()
        if row[0]:self.db.execute('UPDATE titles SET completed_runs=MAX(completed_runs,?) WHERE id=?',(row[1] or 0,title_id))
    def begin_view(self,id,restart=False):
        with self.lock:
            ep=self.db.execute('SELECT * FROM episodes WHERE id=?',(id,)).fetchone()
            if not ep:return ''
            fresh=restart or bool(ep['watched']) or not ep['active_run'] or ep['active_run']==ep['counted_run']
            run=uuid.uuid4().hex if fresh else ep['active_run']
            if fresh:
                reset=bool(restart or ep['watched'] or ep['active_run'] and ep['active_run']==ep['counted_run'])
                self.db.execute('UPDATE episodes SET active_run=?,watched=CASE WHEN ? THEN 0 ELSE watched END,position=CASE WHEN ? THEN 0 ELSE position END,watch_seconds=CASE WHEN ? THEN 0 ELSE watch_seconds END WHERE id=?',(run,reset,reset,reset,id))
            self.db.commit();return run
    def record_progress(self,id,position,duration,finished=False,run_id=None):
        if not math.isfinite(position) or not math.isfinite(duration) or position<0 or duration<0:return
        with self.lock:
            ep=self.db.execute('SELECT * FROM episodes WHERE id=?',(id,)).fetchone()
            if not ep:return
            run=run_id or ep['active_run'] or uuid.uuid4().hex
            complete=bool(finished or duration>0 and position>=duration*.95)
            watched=bool(complete or ep['watched'])
            delta=max(0,position-ep['position']);consumed=ep['watch_seconds']+(delta if delta<=12 else 0)
            increment=int(complete and ep['counted_run']!=run and (duration<=0 or consumed>=duration*.5))
            self.db.execute('UPDATE episodes SET watch_seconds=?,position=?,duration=CASE WHEN ?>0 THEN ? ELSE duration END,watched=?,updated=?,active_run=?,play_count=play_count+?,counted_run=CASE WHEN ?=1 THEN ? ELSE counted_run END WHERE id=?',(consumed,position,duration,duration,int(watched),time.time(),run,increment,increment,run,id))
            if increment:self._update_runs(ep['title_id'])
            self.db.commit()
    def mark_watched(self,id,watched):
        with self.lock:
            ep=self.db.execute('SELECT title_id FROM episodes WHERE id=?',(id,)).fetchone()
            if not ep:return
            self.db.execute('UPDATE episodes SET watched=?,position=CASE WHEN ?=0 THEN 0 ELSE position END,play_count=CASE WHEN ?=1 AND play_count=0 THEN 1 ELSE play_count END,updated=? WHERE id=?',(int(watched),int(watched),int(watched),time.time(),id));self._update_runs(ep['title_id']);self.db.commit()
    def mark_season_watched(self, title_id, season):
        with self.lock, self.db:
            result = self.db.execute('''
                UPDATE episodes
                SET watched=1, play_count=MAX(play_count, 1),
                    counted_run=CASE WHEN play_count=0 THEN active_run ELSE counted_run END, updated=?
                WHERE title_id=? AND season=? AND watched=0
                    AND EXISTS (SELECT 1 FROM titles WHERE id=? AND kind='series')
            ''', (time.time(), title_id, season, title_id))
            if result.rowcount:
                self._update_runs(title_id)
            return result.rowcount
    def soundtrack_items(self,title_id):return self.rows('SELECT * FROM soundtracks WHERE title_id=? ORDER BY id',(title_id,))
    def cues(self,track_id):return self.rows('SELECT c.*,e.season,e.number,e.name AS episode_name,e.available FROM music_cues c JOIN episodes e ON e.id=c.episode_id WHERE c.track_id=? AND c.verified=1 ORDER BY e.season,e.number,c.seconds',(track_id,))
