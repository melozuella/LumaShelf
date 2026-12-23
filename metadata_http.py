"""Bounded retries and public metadata cache; never caches videos or API credentials."""
import hashlib,json,time,threading
from pathlib import Path
from urllib.parse import urlsplit
import httpx

class MetadataError(ValueError):
    def __init__(self,message,status=None):super().__init__(message);self.status=status

class MetadataHTTP:
    lock=threading.Lock();last_call=0.
    def __init__(self,state,client=None,sleep=time.sleep):
        self.cache=Path(state)/'metadata-cache';self.cache.mkdir(exist_ok=True);self.client=client;self.sleep=sleep;self.offline=False
    def clear(self):
        for p in self.cache.glob('*.json'):p.unlink(missing_ok=True)
    def request(self,url,params=None):
        host=urlsplit(url).hostname
        if host not in ('api.tvmaze.com','itunes.apple.com','v2.sg.media-imdb.com'):raise MetadataError('Desteklenmeyen bilgi kaynağı.')
        service='TVmaze' if host=='api.tvmaze.com' else 'iTunes' if host=='itunes.apple.com' else 'IMDb';key=hashlib.sha256(json.dumps([url,params],sort_keys=True).encode()).hexdigest();path=self.cache/(key+'.json');cached=None
        try:cached=json.loads(path.read_text(encoding='utf-8'))
        except (OSError,ValueError):pass
        if not isinstance(cached,dict) or 'data' not in cached or not isinstance(cached.get('time'),(int,float)):cached=None
        if cached and (time.time()-cached['time']<3600 or self.offline and time.time()-cached['time']<7*86400):return cached['data']
        owned=self.client is None;client=self.client or httpx.Client(timeout=httpx.Timeout(15,connect=8),follow_redirects=True,headers={'User-Agent':'LumaShelf/0.1.0 (personal metadata library)'})
        error=None
        try:
            for attempt in range(3):
                try:
                    if host=='api.tvmaze.com':
                        with self.lock:
                            wait=max(0,.55-(time.monotonic()-type(self).last_call))
                            if wait:self.sleep(wait)
                            type(self).last_call=time.monotonic()
                    r=client.get(url,params=params)
                    if r.status_code in (429,500,502,503,504):
                        if attempt<2:
                            try:delay=max(.6*(attempt+1),min(4.,float(r.headers.get('Retry-After','0'))))
                            except ValueError:delay=.6*(attempt+1)
                            self.sleep(delay);continue
                    if r.status_code==404:raise MetadataError(service+' kaydı bulunamadı. Bağlantıyı veya numarayı kontrol et.',404)
                    if not r.is_success:raise MetadataError(service+f' isteği tamamlanamadı (HTTP {r.status_code}). '+('Biraz bekleyip yeniden dene.' if r.status_code==429 else 'Bağlantını kontrol edip yeniden dene.'),r.status_code)
                    try:data=r.json()
                    except ValueError:raise MetadataError(service+' okunabilir bir yanıt vermedi. Yeniden dene.')
                    try:
                        temporary=path.with_suffix('.tmp');temporary.write_text(json.dumps({'time':time.time(),'data':data},ensure_ascii=False),encoding='utf-8');temporary.replace(path)
                    except OSError:pass
                    return data
                except (httpx.TimeoutException,httpx.TransportError) as exc:
                    error=MetadataError(service+' bağlantısına ulaşılamadı. İnterneti / VPN’i kontrol edip yeniden dene.')
                    if attempt<2:self.sleep(.6*(attempt+1));continue
                    break
                except MetadataError as exc:error=exc;break
            if cached and time.time()-cached.get('time',0)<7*86400 and getattr(error,'status',None)!=404:
                self.offline=True;return cached['data']
            raise error or MetadataError(service+' geçici olarak yanıt vermiyor.')
        finally:
            if owned:client.close()
