import os
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

import httpx
import main


class CardTests(IsolatedAsyncioTestCase):
    async def test_text_recommendation_triggers_product_lookup(self):
        product = {'name': 'iPhone', 'image': 'https://example.org/phone.jpg'}
        modes = []

        async def respond(client, url, json):
            modes.append(json.get('toolConfig', {}).get('functionCallingConfig', {}).get('mode'))
            part = {'text': 'iPhone 參考價格：55,900 元'}
            if len(modes) == 2:
                part = {'functionCall': {'name': 'search_products', 'args': {'query': 'iPhone'}}}
            return httpx.Response(200, request=httpx.Request('POST', url),
                                  json={'candidates': [{'content': {'parts': [part]}}]})

        with patch.dict(os.environ, GEMINI_API_KEY='test'), patch.object(
            httpx.AsyncClient, 'post', respond
        ), patch('main.search', return_value={'products': [product]}):
            result = await main.chat(main.Chat(message='全新的 iOS 手機'), SimpleNamespace(client=None))
        self.assertEqual(modes, [None, 'ANY'])
        self.assertEqual(result['products'], [product])
