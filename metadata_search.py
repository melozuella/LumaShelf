"""Turkish discovery hints and strict provider IDs; users still choose the exact remake/version."""
import re,unicodedata
from urllib.parse import urlsplit

def normalized(value):
    value=str(value).casefold().replace('ı','i');return ' '.join(re.sub('[^a-z0-9]+',' ',''.join(c for c in unicodedata.normalize('NFKD',value) if not unicodedata.combining(c))).split())

ALIASES={}

def tvmaze_id(value):
    value=value.strip()
    if re.fullmatch(r'(?:tvmaze[: #]*)?\d+',value,re.I):return int(re.search(r'\d+',value)[0])
    parsed=urlsplit(value)
    if parsed.scheme in ('http','https') and parsed.hostname in ('tvmaze.com','www.tvmaze.com','api.tvmaze.com'):
        match=re.match(r'^/shows/(\d+)(?:/|$)',parsed.path)
        if match:return int(match[1])
    if '://' in value:raise ValueError('TVmaze dizi bağlantısını kullan: https://www.tvmaze.com/shows/555/...')
    return None

def search_item(show):
    from library import plain
    channel=show.get('network') or show.get('webChannel') or {}
    return {'id':show['id'],'name':show['name'],'year':(show.get('premiered') or '')[:4],'description':plain(show.get('summary')),'source':'tvmaze','type':show.get('type',''),'network':channel.get('name',''),'language':show.get('language',''),'genres':show.get('genres') or [],'source_url':show.get('url',''),'poster_url':(show.get('image') or {}).get('medium','')}
