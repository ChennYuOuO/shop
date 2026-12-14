import unittest
from crawler import parse,allowed
class Tests(unittest.TestCase):
    def test_parse(self):
        html='<script type="application/ld+json">{"@type":"Product","name":"測試商品","offers":{"price":"1200","priceCurrency":"TWD"}}</script>'
        self.assertEqual(parse(html,'https://24h.pchome.com.tw/test','PChome')[0]['price'],1200)
    def test_empty(self): self.assertEqual(parse('<html></html>','https://24h.pchome.com.tw/test','PChome'),[])
    def test_allowlist(self):
        self.assertFalse(allowed('https://127.0.0.1/'))
        self.assertFalse(allowed('https://24h.pchome.com.tw.evil.test/'))
        self.assertTrue(allowed('https://24h.pchome.com.tw/test'))
