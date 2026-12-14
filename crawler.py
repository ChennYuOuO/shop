import asyncio, json, re, time, os
from urllib.parse import urlparse, quote, urljoin
from urllib.robotparser import RobotFileParser
import httpx
from bs4 import BeautifulSoup
from cachetools import TTLCache

CACHE=TTLCache(maxsize=256,ttl=900)
LOCK=asyncio.Lock()
AGENT='EcommerceResearchBot/1.0'
SITES={'PChome':'https://24h.pchome.com.tw/search/{}', 'momo':'https://www.momoshop.com.tw/search/{}?viewport=desktop'}
HOSTS={'24h.pchome.com.tw','www.momoshop.com.tw'} | {x.strip().lower() for x in os.getenv('BRAND_HOSTS','www.apple.com,www.sony.com.tw,www.logitech.com').split(',') if x.strip()}

def allowed(url):
    p=urlparse(url)
    return p.scheme=='https' and p.hostname in HOSTS and not p.username and not p.password and p.port in (None,443)

async def fetch(url):
    if not allowed(url): raise ValueError('網址不在允許清單')
    async with LOCK:
        if url in CACHE: return CACHE[url]
        async with httpx.AsyncClient(timeout=12,follow_redirects=False,headers={'User-Agent':AGENT},trust_env=False) as c:
            p=urlparse(url); robots=f'https://{p.hostname}/robots.txt'
            r=await c.get(robots)
            if r.status_code!=200: raise ValueError('無法確認 robots.txt，停止查詢')
            rp=RobotFileParser(); rp.parse(r.text.splitlines())
            if not rp.can_fetch(AGENT,url): raise ValueError('robots.txt 不允許查詢')
            await asyncio.sleep(max(1,rp.crawl_delay(AGENT) or 0))
            async with c.stream('GET',url) as r:
                r.raise_for_status(); chunks=[]; size=0
                async for chunk in r.aiter_bytes():
                    size+=len(chunk)
                    if size>3_000_000: raise ValueError('頁面過大')
                    chunks.append(chunk)
                html=b''.join(chunks).decode(r.encoding or 'utf-8',errors='replace')
            CACHE[url]=html; return html

def parse(html,url,platform):
    soup=BeautifulSoup(html,'html.parser'); out=[]
    def walk(x):
        if isinstance(x,list):
            for y in x: walk(y)
        elif isinstance(x,dict):
            typ=x.get('@type',[])
            if 'Product' in ([typ] if isinstance(typ,str) else typ):
                offer=x.get('offers') or {}; offer=offer[0] if isinstance(offer,list) and offer else offer
                if not isinstance(offer,dict): offer={}
                link=urljoin(url,str(x.get('url') or offer.get('url') or url)); image=x.get('image'); image=image[0] if isinstance(image,list) and image else image
                if isinstance(image,dict): image=image.get('url')
                brand=x.get('brand'); brand=brand.get('name') if isinstance(brand,dict) else brand
                try: price=float(offer.get('price')) if offer.get('priceCurrency')=='TWD' else None
                except (ValueError,TypeError): price=None
                if x.get('name') and allowed(link): out.append({'name':str(x['name'])[:300],'brand':brand,'price':price,'currency':'TWD' if price is not None else None,'stock':str(offer.get('availability','')).split('/')[-1] or None,'url':link,'image':image if isinstance(image,str) and image.startswith('https://') else None,'description':str(x.get('description',''))[:500],'platform':platform,'source':url,'crawled_at':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime())})
            for v in x.values():
                if isinstance(v,(dict,list)): walk(v)
    for s in soup.select('script[type="application/ld+json"]'):
        try: walk(json.loads(s.get_text()))
        except (ValueError,TypeError): pass
    return list({(p['name'],p['url']):p for p in out}.values())[:20]

async def page(url,platform='品牌官網'):
    try:
        html=await fetch(url); products=parse(html,url,platform)
        return {'products':products,'status':'ok' if products else 'no_structured_products','source':url}
    except Exception as e: return {'products':[],'status':'unavailable','reason':str(e)[:200],'source':url}

async def search(query,max_price=None):
    keyword = quote(query.strip(), safe='')
    if keyword in ('', '.', '..'):
        raise ValueError('請提供商品關鍵字')
    results=await asyncio.gather(*(page(base.format(keyword),name) for name,base in SITES.items()))
    products=[p for r in results for p in r['products'] if max_price is None or (p['price'] is not None and p['price']<=max_price)]
    return {'products':products[:30],'sources':[{'source':r['source'],'status':r['status'],'reason':r.get('reason')} for r in results]}
