import re
import unicodedata

NUMBER = r'(\d+(?:\.\d+)?)(萬|万|千|k)?'
RANGE = re.compile(
    r'(?<![\d.])' + NUMBER + r'(?:元|塊)?(?:-|–|—|~|〜|至|到|與|和)(?:nt\$?|\$)?'
    + NUMBER + r'(?![\d.]|gb|tb|吋|歲|公斤|公分|mah|hz|年|月|天|折|%)')
SCALE = {'萬':10000, '万':10000, '千':1000, 'k':1000, None:1}


def price_range(text):
    text = unicodedata.normalize('NFKC', text).lower()
    text = re.sub(r'\s+|(?<=\d),(?=\d{3}(?!\d))', '', text)
    for match in reversed(list(RANGE.finditer(text))):
        a, unit_a, b, unit_b = match.groups()
        # Ignore model numbers and non-price ranges such as iPhone 15-17.
        if not (unit_a or unit_b or max(float(a), float(b)) >= 100
                or re.search(r'預算|價格|價位|元|塊|\$', text)):
            continue
        if not unit_a and unit_b and float(a) <= float(b):
            unit_a = unit_b
        return tuple(sorted((float(a)*SCALE[unit_a], float(b)*SCALE[unit_b])))
    return None


def conversation_range(message, history):
    current = price_range(message)
    if current or re.search(r'預算|不限|改成|改為|以下|以上|以內|[0-9]元', message):
        return current
    if not re.search(r'再|換|只|全新|新品|二手|同樣|剛才|其他|還有|那麼|改看|限定|顏色|品牌', message):
        return None
    for item in reversed(history):
        if item.role == 'user':
            previous = price_range(item.text)
            if previous or re.search(r'預算|不限|以下|以上|以內|[0-9]元', item.text):
                return previous
    return None


def in_budget(product, low, high):
    if low is None and high is None:
        return True
    price = product.get('price')
    return (isinstance(price, (float, int)) and (low is None or price >= low)
            and (high is None or price <= high))
