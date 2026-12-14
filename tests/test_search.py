from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from crawler import handset, phone_request, search
from budget import price_range


class SearchTests(IsolatedAsyncioTestCase):
    def test_ranges(self):
        for text in ['NT$ 10,000 ～ 20,000 元', '1至2萬', '1萬到2萬', '10k-20k', '20000到10000']:
            self.assertEqual(price_range(text), (10000, 20000))
        self.assertIsNone(price_range('iPhone 15-17'))
        self.assertIsNone(price_range('128-256GB'))

    async def test_inclusive_range(self):
        with patch('crawler.page') as page:
            page.return_value = {'source':'test', 'status':'ok',
                                 'products':[{'price':p} for p in [None,999,1000,2000,2001]]}
            result = await search('耳機', 3000, request_text='1000到2000元')
            self.assertEqual([p['price'] for p in result['products']], [1000,2000]*2)

    async def test_new_only(self):
        phone = {'name':'Galaxy S24 Ultra 256GB', 'price':20000}
        others = [dict(phone, name=tag + phone['name']) for tag in
                  ['二手', 'A+級福利品', '整新品', '展示機', '九成新', '近全新']]
        others.append(dict(phone, condition='https://schema.org/UsedCondition'))
        with patch('crawler.page') as page:
            page.return_value = {'source':'test', 'status':'ok', 'products':others + [phone]}
            for text in ['只看新品', '全新手機', '新機', '不要二手']:
                result = await search('Galaxy S24 Ultra', request_text=text)
                self.assertEqual(result['products'], [phone, phone])
            result = await search('二手手機')
            self.assertIn(others[0], result['products'])

    def test_phone_compatible_devices_are_not_phones(self):
        self.assertFalse(handset('【brother】官方直營 標籤帶任選x3★PT-P910BT 智慧型手機/電腦兩用旗艦藍牙玩美標籤機'))
        self.assertFalse(handset('智慧型手機／電腦兩用藍牙設備'))
        self.assertFalse(handset('支援智慧型手機 128GB 行車紀錄器'))
        self.assertTrue(handset('三星 Galaxy S24 Ultra 256GB 智慧型手機'))
        self.assertTrue(phone_request('推薦手機，不要標籤機'))
        self.assertFalse(phone_request('支援手機的標籤機'))

    async def test_phone_and_accessory_intent(self):
        names = ['三星 Galaxy S24 Ultra 256GB', 'Galaxy S24 Ultra 防摔保護殼',
                 'Galaxy S24 Ultra 防窺螢幕保護貼', 'Galaxy S25 Ultra 512GB']
        with patch('crawler.page') as page:
            page.return_value = {'source':'test', 'status':'ok',
                                 'products':[{'name':n} for n in names]}
            result = await search('三星', request_text='找 S24 Ultra 手機，不要配件')
            self.assertEqual([p['name'] for p in result['products']], [names[0]] * 2)
            cases = await search('S24 Ultra 保護殼')
            self.assertIn({'name':names[1]}, cases['products'])

    async def test_search_paths_and_budget(self):
        with patch('crawler.page') as page:
            page.return_value = {
                'source': 'test', 'status': 'ok',
                'products': [{'price': 2000}, {'price': 2001}, {'price': None}],
            }
            result = await search('耳機 A/B', 2000)
        keyword = '%E8%80%B3%E6%A9%9F%20A%2FB'
        self.assertCountEqual([call.args[0] for call in page.await_args_list], [
            f'https://24h.pchome.com.tw/search/{keyword}',
            f'https://www.momoshop.com.tw/search/{keyword}?viewport=desktop',
        ])
        self.assertEqual(result['products'], [{'price': 2000}, {'price': 2000}])
