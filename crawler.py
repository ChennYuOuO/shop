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

def product_rating(product):
    rating = product.get('aggregateRating')
    if not isinstance(rating, dict):
        return None
    try:
        score = float(rating.get('ratingValue'))
        if float(rating.get('bestRating', 5)) == 5 and 0 < score <= 5:
            return score
    except (TypeError, ValueError):
        return None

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
                condition = offer.get('itemCondition') or x.get('itemCondition')
                if x.get('name') and allowed(link): out.append({'name':str(x['name'])[:300],'brand':brand,'condition':condition,'rating':product_rating(x),'price':price,'currency':'TWD' if price is not None else None,'stock':str(offer.get('availability','')).split('/')[-1] or None,'url':link,'image':image if isinstance(image,str) and image.startswith('https://') else None,'description':str(x.get('description',''))[:500],'platform':platform,'source':url,'crawled_at':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime())})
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

PHONE = re.compile(
    r'手機|智慧型電話|smartphone|iphone|pixel\s*\d|xperia|zenfone|rog\s*phone|'
    r'galaxy\s*(?:[samz]\s*\d|z?\s*(?:fold|flip))|(?<![a-z])s2\d(?!\d)|'
    r'(?:紅米|小米|xiaomi|redmi|oppo|vivo|realme|poco|honor)\s*(?:note|find|[a-z])?\s*\d', re.I)
ACCESSORY = re.compile(
    r'配件|殼|保護套|皮套|背蓋|邊框|保護貼|保貼|鏡頭貼|玻璃貼|螢幕貼|貼膜|鋼化|防窺|'
    r'支架|手機架|車架|掛繩|掛帶|背帶|充電|傳輸線|數據線|行動電源|耳機|觸控筆|'
    r'手機包|防水袋|散熱器|轉接|維修|替換|電池更換|適用於|\b(?:case|cover|protector|charger)\b', re.I)
DEVICE = re.compile(r'空機|智慧型?手機|摺疊手機|電競手機|老人機|(?:16|32|64|128|256|512|1024)\s*G(?:B)?(?![a-z])|[12]\s*TB', re.I)

OTHER_DEVICE = re.compile(
    r'標籤(?:帶|紙|機|印表)|貼標機|印表機|打印機|列印機|相印機|掃描器|讀卡機|'
    r'平板|筆電|手錶|記憶卡|隨身碟|硬碟|ipad|galaxy\s*tab|printer|label\s*maker|'
    r'投影機|攝影機|行車紀錄器|監視器|麥克風|喇叭|鍵盤|滑鼠|'
    r'手機\s*[/／、與和]\s*電腦|電腦\s*[/／、與和]\s*(?:智慧型?)?手機', re.I)

def phone_request(text):
    intent = re.sub(r'(?:不要|不含|不需(?:要)?|排除|不用)[^，。！？,]*', '', text)
    return bool(PHONE.search(text) and not ACCESSORY.search(intent) and not OTHER_DEVICE.search(intent))

MODEL = re.compile(r'(?<![a-z])(?:s2\d|iphone\s*\d{1,2}|pixel\s*\d{1,2})(?!\d)(?:\s*(?:ultra|pro\s*max|pro\s*xl|pro|plus|mini|fe|\+))?', re.I)

def handset(title, models=()):
    # Ignore bonus accessories after the actual handset description.
    core = re.split(r'加贈|附贈|送好禮|贈送|\+送', title, maxsplit=1)[0]
    normalized = re.sub(r'\s+', '', core.lower()).replace('plus', '+')
    if models and not any(m in normalized for m in models):
        return False
    title_only = core.rstrip(' ）)】')
    model = MODEL.search(title_only)
    ends_with_model = model and model.end() == len(title_only)
    return bool((DEVICE.search(core) or ends_with_model)
                and not ACCESSORY.search(core) and not OTHER_DEVICE.search(core))

NON_NEW = re.compile(
    r'二手|中古|福利(?:品|機)|整新|翻新|官翻|展示(?:品|機)|樣品機|拆封品|開箱品|'
    r'二次良品|近全新|非全新|非新品|[八九89][五八九589]?成新|[89][0-9]%新|'
    r'usedcondition|refurbishedcondition|damagedcondition|'
    r'(?<![a-z])(?:used|refurbished|renewed|pre[- ]?owned|open[- ]?box)(?![a-z])', re.I)

def wants_new(text):
    text = re.sub(r'\s+', '', text)
    if re.search(r'(?:不要|排除|不含|不接受|不考慮|不需(?:要)?)(?:任何)?(?:二手|中古|福利|整新|翻新|展示)', text):
        return True
    if NON_NEW.search(text) or re.search(r'(?:不要|不需(?:要)?|不限)(?:全新|新品|新機)', text):
        return False
    return bool(re.search(r'全新|新品|新機|新手機|未拆封|一手貨', text))

def is_non_new(product):
    for field in ('name', 'condition'):
        value = str(product.get(field) or '')
        if NON_NEW.search(value) or NON_NEW.search(re.sub(r'\s+', '', value)):
            return True
    return False

from budget import in_budget, price_range

async def search(query,max_price=None, *, request_text='', min_price=None):
    min_price, max_price = price_range(request_text) or (min_price, max_price)
    keyword = quote(query.strip(), safe='')
    if keyword in ('', '.', '..'):
        raise ValueError('請提供商品關鍵字')
    results=await asyncio.gather(*(page(base.format(keyword),name) for name,base in SITES.items()))
    phones = phone_request(request_text) if PHONE.search(request_text) else phone_request(query)
    new_only = wants_new(request_text) or (not NON_NEW.search(request_text) and wants_new(query))
    models = [re.sub(r'\s+', '', m.lower()).replace('plus', '+')
              for m in (MODEL.findall(request_text) or MODEL.findall(query))]
    products=[p for r in results for p in r['products']
              if (not phones or handset(p['name'], models))
              and (not new_only or not is_non_new(p))
              and in_budget(p, min_price, max_price)]
    return {'products':products[:30],'sources':[{'source':r['source'],'status':r['status'],'reason':r.get('reason')} for r in results]}
