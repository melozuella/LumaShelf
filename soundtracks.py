"""Soundtrack discovery with cached catalog results."""
import json,re,time,threading,unicodedata,hashlib
from urllib.parse import quote,urlsplit,urljoin
from difflib import SequenceMatcher
import httpx
from library import plain

ALIASES={}
def normalize(value):
    value=str(value).casefold().replace('ı','i');return ' '.join(re.sub(r'[^a-z0-9]+',' ',''.join(c for c in unicodedata.normalize('NFKD',value) if not unicodedata.combining(c))).split())
def search_links(name,artist=''):
    query=(name+' '+artist).strip();return 'https://www.youtube.com/results?search_query='+quote(query),'https://open.spotify.com/search/'+quote(query)
class Soundtracks:
    _lock=threading.Lock();_last={}
    def __init__(self,lib):self.lib=lib
    def get(self,url,params=None,provider='apple'):
        gap=3.2 if provider=='apple' else 1.1
        with self._lock:
            wait=max(0,gap-(time.monotonic()-self._last.get(provider,0)))
            if wait:threading.Event().wait(wait)
            self._last[provider]=time.monotonic()
            with httpx.Client(timeout=22,follow_redirects=True,headers={'User-Agent':'LumaShelf/0.1.0 (personal desktop media library)'}) as client:
                r=client.get(url,params=params);r.raise_for_status();return r.json()
    def canonical(self,title):
        if title.get('music_query'):return ALIASES.get(normalize(title['music_query']),title['music_query'])
        if title.get('source')=='tvmaze' and title.get('remote_id'):
            try:
                show=self.get(f"https://api.tvmaze.com/shows/{int(title['remote_id'])}",provider='tvmaze');title['_music_animation']=show.get('type')=='Animation';title['_music_network']=(show.get('webChannel') or show.get('network') or {}).get('name','');return show['name']
            except (httpx.HTTPError,ValueError,KeyError):pass
        return ALIASES.get(normalize(title['name']),title['name'])
    def due(self,title):
        last=self.lib.one('SELECT * FROM soundtrack_scan WHERE title_id=?',(title['id'],))
        signature=title.get('music_query') or title['name']+'|'+str(title.get('remote_id'))
        return not last or last['query']!=signature or time.time()-last['checked']>(900 if last['status']=='unavailable' else 7*86400)
    def scan(self,title_id,force=False):
        title=self.lib.title(title_id)
        if not title:return 'İçerik bulunamadı.'
        if not force and not self.due(title):return 'Kayıtlı soundtrack kullanılıyor.'
        signature=title.get('music_query') or title['name']+'|'+str(title.get('remote_id'));query=self.canonical(title);tracks=[];errors=[]
        try:tracks=self.apple(query,title)
        except Exception as error:errors.append(type(error).__name__)
        if not tracks:
            try:tracks=self.musicbrainz(query)
            except Exception as error:errors.append(type(error).__name__)
        for track in tracks:
            youtube,spotify=search_links(track['name'],track['artist'])
            self.lib.execute('INSERT INTO soundtracks(title_id,track_key,name,artist,album,youtube_url,spotify_url,source_url,source,duration) VALUES(?,?,?,?,?,?,?,?,?,?) ON CONFLICT(title_id,track_key) DO UPDATE SET name=excluded.name,artist=excluded.artist,album=excluded.album,source_url=excluded.source_url',(title_id,track['key'],track['name'],track['artist'],track['album'],youtube,spotify,track['url'],track['source'],track.get('duration',0)))
        message=f'{len(tracks)} soundtrack parçası bulundu.' if tracks else ('Servise erişilemedi; daha sonra yeniden dene.' if errors else 'Katalogda eşleşen soundtrack bulunamadı. Özgün adla yeniden arayabilirsin.')
        self.lib.execute('INSERT INTO soundtrack_scan VALUES(?,?,?,?,?) ON CONFLICT(title_id) DO UPDATE SET query=excluded.query,checked=excluded.checked,status=excluded.status,message=excluded.message',(title_id,signature,time.time(),'found' if tracks else 'unavailable' if errors else 'empty',message))
        return message
    def apple(self,query,title):
        data=self.get('https://itunes.apple.com/search',{'term':query,'entity':'album','media':'music','limit':25,'country':'US'});base=normalize(query);candidates=[];animation=title.get('_music_animation') or any(x in normalize(title.get('genres','')) for x in ['animasyon','animation','animated','anime'])
        for album in data.get('results',[]):
            name=normalize(album.get('collectionName',''));genre=normalize(album.get('primaryGenreName',''))
            if base not in name or not ('soundtrack' in genre or any(x in name for x in ['soundtrack','music from','original score'])):continue
            if any(x in name for x in ['tribute','cover','epic collection','karaoke','piano collection']):continue
            if animation and 'netflix' in name and 'animated' not in name:continue
            score=10+int('animated' in name and animation)*10+int('original' in name)*2+int('netflix' in name and normalize(title.get('_music_network',''))=='netflix' and not animation)*20+int(str(album.get('releaseDate',''))[:4]==str(title.get('year','')))*3
            candidates.append((score,album))
        candidates.sort(key=lambda x:x[0],reverse=True)
        if not candidates:return []
        artist=candidates[0][1].get('artistId');chosen=[x[1] for x in candidates if x[1].get('artistId')==artist][:3];tracks=[]
        for album in chosen:
            data=self.get('https://itunes.apple.com/lookup',{'id':album['collectionId'],'entity':'song','limit':200,'country':'US'})
            for t in data.get('results',[]):
                if t.get('kind')!='song':continue
                tracks.append({'key':'apple:'+str(t['trackId']),'name':t['trackName'],'artist':t.get('artistName',''),'album':t.get('collectionName',''),'url':t.get('trackViewUrl') or album.get('collectionViewUrl',''),'source':'Apple Music / iTunes','duration':(t.get('trackTimeMillis') or 0)/1000})
        return tracks
    def musicbrainz(self,query):
        escaped=query.replace('"',' ');raw=self.get('https://musicbrainz.org/ws/2/release-group/',{'query':f'releasegroup:"{escaped}" AND secondarytype:soundtrack','fmt':'json','limit':5},'musicbrainz');matches=[]
        for group in raw.get('release-groups',[]):
            if normalize(query) in normalize(group.get('title','')) and int(group.get('score',0))>=85:matches.append(group)
        if not matches:return []
        group=self.get('https://musicbrainz.org/ws/2/release-group/'+matches[0]['id'],{'inc':'releases','fmt':'json'},'musicbrainz');releases=group.get('releases',[])
        if not releases:return []
        release=self.get('https://musicbrainz.org/ws/2/release/'+releases[0]['id'],{'inc':'recordings+artist-credits','fmt':'json'},'musicbrainz');tracks=[]
        for medium in release.get('media',[]):
            for t in medium.get('tracks',[]):
                recording=t.get('recording',{});artist=''.join(a.get('name','')+a.get('joinphrase','') for a in (t.get('artist-credit') or recording.get('artist-credit') or release.get('artist-credit') or []) if isinstance(a,dict))
                tracks.append({'key':'mb:'+str(recording.get('id') or t['id']),'name':t.get('title') or recording.get('title',''),'artist':artist,'album':release.get('title',''),'source':'MusicBrainz','url':'https://musicbrainz.org/release/'+release['id'],'duration':(t.get('length') or 0)/1000})
        return tracks
