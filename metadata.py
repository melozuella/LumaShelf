"""Provider discovery, previews and atomic metadata updates with explicit replacement controls."""
import json,hashlib,re,time
from pathlib import Path
from urllib.parse import urlsplit,quote
import httpx
from library import plain
from metadata_http import MetadataHTTP,MetadataError
from metadata_search import ALIASES,normalized,tvmaze_id,search_item

def artwork_host(host):
    return bool(host and (host in ('static.tvmaze.com','m.media-amazon.com') or host.endswith('.mzstatic.com')))

class Metadata:
    def __init__(self,library,client=None):
        self.lib,self.client=library,client;self.http=MetadataHTTP(library.state,client);self.search_note=''
    def request(self,url,params=None):return self.http.request(url,params)
    def clear_cache(self):self.http.clear()
    def search(self,query,kind='series',year=''):
        query=query.strip();self.http.offline=False;self.search_note=''
        if not query:raise ValueError('Bir dizi adı veya TVmaze bağlantısı yaz.')
        if len(query)>300:raise ValueError('Arama metni çok uzun.')
        if kind=='series':
            direct=tvmaze_id(query)
            if direct is None:
                linked=next((t for t in self.lib.titles() if t['source']=='tvmaze' and t.get('remote_id') and normalized(t['name'])==normalized(query)),None)
                if linked:direct=linked['remote_id'];self.search_note='Önceden eşleştirdiğin TVmaze kaydı getirildi.'
            if direct is not None:
                try:return [search_item(self.request(f'https://api.tvmaze.com/shows/{int(direct)}'))]
                except MetadataError as exc:
                    if exc.status==404:return []
                    raise
            hint=ALIASES.get(normalized(query));queries=[hint[0]] if hint else [query];items={}
            for term in queries:
                raw=self.request('https://api.tvmaze.com/search/shows',{'q':term})
                if not isinstance(raw,list):raise MetadataError('TVmaze arama yanıtı okunamadı. Yeniden dene.')
                for entry in raw[:20]:
                    show=entry.get('show') or {}
                    if show.get('id') and show.get('name'):items[show['id']]=search_item(show)
            if hint:self.search_note=f'Türkçe ad eşleştirmesi: {hint[0]}. Yıl ve yapım türünü kontrol et.'
            if self.http.offline:self.search_note+=' Bağlantı yerine kayıtlı son sonuçlar kullanılıyor.'
            return sorted(items.values(),key=lambda x:(-int(bool(year) and str(x['year'])==str(year)),-int(bool(hint) and x['type']==hint[1]),x['name'],x['year']))[:20]


        items={}
        for country in ('tr','us'):
            raw=self.request('https://itunes.apple.com/search',{'term':query,'entity':'movie','country':country,'limit':25})
            for x in raw.get('results',[]):
                if x.get('kind')=='feature-movie' and x.get('trackId'):
                    items.setdefault(x['trackId'],{'id':x['trackId'],'name':x.get('trackName',''),'year':x.get('releaseDate','')[:4],'description':plain(x.get('longDescription') or x.get('shortDescription')),'source':'itunes','type':'Film','network':'iTunes · '+country.upper(),'language':'','genres':[x.get('primaryGenreName','')],'country':country})
        if not items:
            term=normalized(query).strip()
            raw=self.request('https://v2.sg.media-imdb.com/suggestion/'+quote(term[:1] or 'a',safe='')+'/'+quote(term,safe='')+'.json')
            for x in raw.get('d',[]):
                if x.get('qid')!='movie' or not re.fullmatch(r'tt\d+',x.get('id','')):continue
                ident=int(x['id'][2:]);cast=x.get('s','')
                items[ident]={'id':ident,'name':x.get('l',''),'year':str(x.get('y','')),'description':'Oyuncular: '+cast if cast else '', 'source':'imdb','type':'Film','network':'IMDb','language':'','genres':[], 'poster_url':(x.get('i') or {}).get('imageUrl','')}
            self.search_note='Ücretsiz IMDb araması: ad, yıl, oyuncular ve poster. Konu özeti bu kaynakta yoktur.'
            return sorted(items.values(),key=lambda x:(-int(bool(year) and x['year']==str(year)),x['name']))[:30]
        self.search_note='Ücretsiz iTunes film kataloğu. Yıl ve adı kontrol et; bazı filmler katalogda bulunmayabilir.'
        return sorted(items.values(),key=lambda x:(-int(bool(year) and x['year']==str(year)),x['name']))[:30]


    def image(self,url):
        if not url:return ''
        p=urlsplit(url)
        if p.scheme!='https' or not artwork_host(p.hostname):return ''
        target=self.lib.cache/(hashlib.sha256(url.encode()).hexdigest()+'.jpg')
        if target.exists():return str(target)
        with httpx.Client(timeout=httpx.Timeout(15,connect=8),follow_redirects=True) as client:
            with client.stream('GET',url) as r:
                r.raise_for_status()
                if not artwork_host(urlsplit(str(r.url)).hostname):return ''
                content=bytearray()
                for chunk in r.iter_bytes():
                    content.extend(chunk)
                    if len(content)>15*1024*1024:raise ValueError('Görsel boyutu çok büyük.')
        from PySide6.QtGui import QImage
        image=QImage.fromData(content)
        if image.isNull():return ''
        image.save(str(target),'JPG');return str(target)
    def details(self,title_id,selected):
        title=self.lib.title(title_id)
        if not title:raise ValueError('Kütüphane kaydı bulunamadı.')
        warnings=[]
        if selected['source']=='tvmaze':
            if title['kind']!='series':raise ValueError('TVmaze eşleştirmesi yalnızca diziler içindir.')
            show=self.request(f"https://api.tvmaze.com/shows/{int(selected['id'])}")
            episodes=self.request(f"https://api.tvmaze.com/shows/{int(selected['id'])}/episodes",{'specials':1})
            if not isinstance(show,dict) or not show.get('name') or not isinstance(episodes,list):raise MetadataError('TVmaze bölüm yanıtı eksik. Yeniden dene.')
            try:images=self.request(f"https://api.tvmaze.com/shows/{int(selected['id'])}/images")
            except (ValueError,httpx.HTTPError):images=[];warnings.append('Vitrin görsellerine ulaşılamadı; bölüm bilgileri kullanılabilir.')
        elif selected['source']=='imdb':
            if title['kind']!='movie':raise ValueError('Bu eşleştirme filmler içindir.')
            show=dict(selected);episodes=[];images=[]
        elif selected['source']=='itunes':
            if title['kind']!='movie':raise ValueError('Bu eşleştirme filmler içindir.')
            result=self.request('https://itunes.apple.com/lookup',{'id':int(selected['id']),'country':selected.get('country','tr')})
            show=next((x for x in result.get('results',[]) if x.get('trackId')==int(selected['id']) and x.get('kind')=='feature-movie'),None)
            if not show:raise MetadataError('Film kaynağı bulunamadı; yeniden ara.')
            episodes=[];images=[]
        else:
            raise ValueError('Desteklenmeyen kaynak')

        numbered=[e for e in episodes if isinstance(e,dict) and isinstance(e.get('number'),int) and isinstance(e.get('season'),int)]
        source_pairs={(e['season'],e['number']) for e in numbered};local=self.lib.episodes(title_id)
        matched=[e for e in local if (e['season'],e['number']) in source_pairs];locked=[e for e in matched if e['metadata_locked']]
        if self.http.offline:warnings.append('Bağlantı yerine son 7 gündeki kayıtlı bilgiler kullanıldı.')
        return {'selected':dict(selected),'show':show,'episodes':numbered,'images':images if isinstance(images,list) else [],'warnings':warnings,'matched':len(matched),'locked':len(locked),'unmatched':len(local)-len(matched) if selected['source']=='tvmaze' else 0,'seasons':sorted({e['season'] for e in numbered}),'title_id':title_id}
    def apply(self,title_id,selected,replace_existing=False,replace_episodes=False,refresh_thumbs=False,prepared=None):
        title=self.lib.title(title_id)
        if not title:raise ValueError('İçerik bulunamadı.')
        bundle=prepared or self.details(title_id,selected)
        if bundle['title_id']!=title_id or bundle['selected']['source']!=selected['source'] or int(bundle['selected']['id'])!=int(selected['id']):raise ValueError('Önizleme seçilen içerikle eşleşmiyor; yeniden seç.')
        show=bundle['show'];warnings=list(bundle['warnings']);tv=selected['source']=='tvmaze';images=bundle['images'];episodes=bundle['episodes'];downloaded={}
        if tv:
            poster_url=(show.get('image') or {}).get('original','')
            backdrop_url=next((x.get('resolutions',{}).get('original',{}).get('url','') for x in images if x.get('type')=='background'),'')
            values={'description':plain(show.get('summary')),'year':(show.get('premiered') or '')[:4],'genres':', '.join(show.get('genres') or [])};source_url=show.get('url','');canonical=show['name']
        elif selected['source']=='imdb':
            poster_url=show.get('poster_url','');backdrop_url=''
            values={'description':show.get('description',''),'year':show.get('year',''),'genres':''}
            source_url=f"https://www.imdb.com/title/tt{int(selected['id']):07d}/";canonical=show.get('name','')
        elif selected['source']=='itunes':
            poster_url=show.get('artworkUrl100','').replace('100x100bb','600x600bb');backdrop_url=''
            values={'description':plain(show.get('longDescription') or show.get('shortDescription')),'year':show.get('releaseDate','')[:4],'genres':show.get('primaryGenreName','')}
            source_url=show.get('trackViewUrl','');canonical=show.get('trackName','')
        else:
            raise ValueError('Desteklenmeyen kaynak')
        def safe_image(url):
            try:return self.image(url)
            except (OSError,ValueError,httpx.HTTPError):warnings.append('Bazı görseller indirilemedi; mevcut görseller korundu.');return ''
        for field,url in [('poster',poster_url),('backdrop',backdrop_url)]:
            if replace_existing or not title[field]:
                path=safe_image(url)
                if path:values[field]=path
        meta={(e['season'],e['number']):e for e in episodes};local=self.lib.episodes(title_id)
        for ep in local:
            item=meta.get((ep['season'],ep['number']))
            if item and (replace_episodes or not ep['metadata_locked']) and (refresh_thumbs or not ep['thumb']):
                url=(item.get('image') or {}).get('medium','');image=safe_image(url) if url else ''
                if image:downloaded[ep['id']]=image
        # SQLite-only safety snapshot; posters already on disk remain cached.
        import sqlite3,uuid
        backups=self.lib.state/'metadata-backups';backups.mkdir(exist_ok=True);backup=backups/(time.strftime('%Y%m%d-%H%M%S')+'-'+uuid.uuid4().hex[:6]+'.sqlite')
        applied=0;protected=0
        with self.lib.lock:
            with sqlite3.connect(backup) as destination:self.lib.db.backup(destination)
            try:
                # Read the latest local fields so edits made during network access are preserved.
                latest=self.lib.title(title_id);updates={k:v for k,v in values.items() if v and (replace_existing or not latest.get(k))};updates.update(source=selected['source'],remote_id=int(selected['id']),source_url=source_url,music_query=canonical)
                self.lib.db.execute('UPDATE titles SET '+','.join(k+'=?' for k in updates)+' WHERE id=?',(*updates.values(),title_id))
                for ep in episodes:
                    self.lib.db.execute('INSERT INTO episode_metadata(title_id,season,number,name,description,image) VALUES(?,?,?,?,?,?) ON CONFLICT(title_id,season,number) DO UPDATE SET name=excluded.name,description=excluded.description,image=excluded.image',(title_id,ep['season'],ep['number'],ep.get('name') or '',plain(ep.get('summary')),(ep.get('image') or {}).get('medium','')))
                for ep in self.lib.episodes(title_id):
                    item=meta.get((ep['season'],ep['number']))
                    if not item:continue
                    if ep['metadata_locked'] and not replace_episodes:protected+=1;continue
                    self.lib.db.execute('UPDATE episodes SET name=?,description=?,thumb=?,metadata_locked=0 WHERE id=?',(item.get('name') or ep['name'],plain(item.get('summary')) or ep['description'],downloaded.get(ep['id']) or ep['thumb'],ep['id']));applied+=1
                    self.lib.db.execute('DELETE FROM localized_metadata WHERE title_id=? AND season=? AND number=?',(title_id,ep['season'],ep['number']))
                self.lib.db.commit()
            except Exception:self.lib.db.rollback();raise
        count=len(episodes);message=(f'{applied} mevcut bölüm güncellendi; {protected} elle düzenlenen bölüm korundu. {count} bölümün kaynak bilgisi saklandı.' if tv else 'Film bilgileri kaydedildi.');message+=' Mevcut kimlik/görseller '+('değiştirildi.' if replace_existing else 'korundu; boş alanlar dolduruldu.')
        if tv:message+=' TVmaze metinleri kaynak dilindedir.'
        if warnings:message+=' '+' '.join(dict.fromkeys(warnings))
        return message
