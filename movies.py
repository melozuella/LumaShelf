"""A movie links one exact file, never scans its siblings as episodes."""
from pathlib import Path
import os,time

class MovieSources:
    def normalize_movie_sources(self):
        # Preserve the existing episode ID/history when upgrading legacy single-file movies.
        with self.lock:
            for title in self.db.execute("SELECT id FROM titles WHERE kind='movie'").fetchall():
                items=self.db.execute('SELECT * FROM episodes WHERE title_id=?',(title['id'],)).fetchall()
                if len(items)!=1:continue
                ep=items[0]
                same=self.db.execute('SELECT id FROM folders WHERE title_id=? AND path=?',(title['id'],ep['path'])).fetchone()
                if same and same['id']!=ep['folder_id']:
                    self.db.execute('UPDATE episodes SET folder_id=? WHERE id=?',(same['id'],ep['id']));ep=self.db.execute('SELECT * FROM episodes WHERE id=?',(ep['id'],)).fetchone()
                self.db.execute('UPDATE folders SET path=?,season=0 WHERE id=?',(ep['path'],ep['folder_id']))
                self.db.execute('UPDATE episodes SET season=0,number=1 WHERE id=?',(ep['id'],))
                self.db.execute('DELETE FROM folders WHERE title_id=? AND id<>? AND NOT EXISTS(SELECT 1 FROM episodes WHERE folder_id=folders.id)',(title['id'],ep['folder_id']))
            self.db.commit()
    def set_movie_source(self,title_id,path):
        from library import VIDEO_EXT
        path=Path(path).resolve()
        if not path.is_file() or path.suffix.lower() not in VIDEO_EXT:raise ValueError('Desteklenen bir video dosyası seç.')
        key=os.path.normcase(str(path))
        with self.scan_lock,self.lock:
            title=self.title(title_id)
            if not title or title['kind']!='movie':raise ValueError('Tek video kaynağı yalnızca filmler içindir.')
            for source in self.folders():
                linked=Path(os.path.normcase(str(Path(source['path']).resolve())))
                candidate=Path(key)
                if source['title_id']!=title_id and (linked==candidate or linked in candidate.parents or candidate in linked.parents):raise ValueError('Bu dosya başka bir içeriğin bağlı kaynağıyla örtüşüyor.')
            taken=self.one('SELECT title_id FROM episodes WHERE path_key=?',(key,))
            if taken and taken['title_id']!=title_id:raise ValueError('Bu video başka bir içeriğe bağlı.')
            try:
                old=self.db.execute('SELECT * FROM episodes WHERE title_id=? ORDER BY (path_key=?) DESC,id',(title_id,key)).fetchone()
                self.db.execute('INSERT INTO folders(title_id,path,season) VALUES(?,?,0) ON CONFLICT(title_id,path) DO UPDATE SET season=0',(title_id,str(path)))
                folder=self.db.execute('SELECT id FROM folders WHERE title_id=? AND path=?',(title_id,str(path))).fetchone()[0]
                if old:
                    changed=old['path_key']!=key
                    self.db.execute('UPDATE episodes SET folder_id=?,path=?,path_key=?,season=0,number=1,available=1,size=CASE WHEN ? THEN -1 ELSE size END,mtime=CASE WHEN ? THEN -1 ELSE mtime END WHERE id=?',(folder,str(path),key,changed,changed,old['id']));keep=old['id']
                else:
                    keep=self.db.execute('INSERT INTO episodes(title_id,folder_id,path,path_key,season,number,name,size,mtime,updated) VALUES(?,?,?,?,0,1,?,-1,-1,?)',(title_id,folder,str(path),key,title['name'],time.time())).lastrowid
                self.db.execute('DELETE FROM episodes WHERE title_id=? AND id<>?',(title_id,keep))
                self.db.execute('DELETE FROM folders WHERE title_id=? AND id<>?',(title_id,folder));self.db.commit();return keep
            except Exception:self.db.rollback();raise
