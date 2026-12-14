from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from crawler import search


class SearchTests(IsolatedAsyncioTestCase):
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
