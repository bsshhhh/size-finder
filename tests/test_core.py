import unittest

from sizefinder.cache import Cache
from sizefinder.finder import find
from sizefinder.match import match_product, parse_conditions
from sizefinder.measures import normalize
from sizefinder.sources import musinsa

LIST = {"data": {"list": [
    {"goodsNo": 1, "goodsName": "와이드 데님", "brandName": "A", "price": 59000, "thumbnail": "t1", "goodsLinkUrl": "https://www.musinsa.com/products/1", "isSoldOut": False},
    {"goodsNo": 2, "goodsName": "슬림 슬랙스", "brandName": "B", "price": 39000, "thumbnail": "t2", "goodsLinkUrl": "https://www.musinsa.com/products/2", "isSoldOut": False},
    {"goodsNo": 3, "goodsName": "품절 바지", "brandName": "C", "price": 10000, "thumbnail": "t3", "isSoldOut": True},
], "pagination": {"hasNext": True, "nextPageUrl": "https://api.musinsa.com/api2/dp/v2/plp/goods?page=2&hmacId=x"}}}
PAGE2 = {"data": {"list": [
    {"goodsNo": 4, "goodsName": "2페이지 바지", "brandName": "D", "price": 20000, "thumbnail": "t4", "isSoldOut": False},
], "pagination": {"hasNext": False}}}

SIZES = {
    "1": {"data": {"sizes": [
        {"name": "S", "items": [{"name": "총장", "value": 100}, {"name": "허리단면", "value": 38}, {"name": "허벅지단면", "value": 33}]},
        {"name": "M", "items": [{"name": "총장", "value": 102}, {"name": "허리단면", "value": 40}, {"name": "허벅지단면", "value": 34}]},
    ]}},
    "2": {"data": {"sizes": [
        {"name": "30", "items": [{"name": "총장", "value": 95}, {"name": "허리 단면", "value": 39}, {"name": "허벅지", "value": 28}]},
    ]}},
    "3": {"data": None},
    "4": {"meta": {"result": "SUCCESS"}, "data": None},
}


class FakeClient:
    def __init__(self):
        self.calls = []

    def get_json(self, url, delay=None):
        self.calls.append(url)
        if "plp/goods" in url:
            if "hmacId=x" in url:
                return PAGE2
            return LIST if "page=" not in url or "page=1" in url else {"data": {"list": []}}
        for no, body in SIZES.items():
            if f"/goods/{no}/actual-size" in url:
                return body
        return None


class Tests(unittest.TestCase):
    def test_normalize(self):
        self.assertEqual(normalize("허리 단면"), "허리단면")
        self.assertEqual(normalize("허벅지"), "허벅지단면")
        self.assertEqual(normalize("총장(cm)"), "총장")
        self.assertEqual(normalize("기타"), "기타")

    def test_parse_actual_size(self):
        t = musinsa.parse_actual_size(SIZES["1"])
        self.assertEqual(t["M"]["총장"], 102.0)
        self.assertEqual(musinsa.parse_actual_size(SIZES["3"]), {})
        self.assertEqual(musinsa.parse_actual_size(None), {})

    def test_real_musinsa_response(self):
        import json, pathlib
        body = json.loads((pathlib.Path(__file__).parent / "fixtures/musinsa_actual_size.json").read_text(encoding="utf-8"))
        t = musinsa.parse_actual_size(body)
        self.assertEqual(list(t), ["1SIZE", "2SIZE"])
        self.assertEqual(t["2SIZE"]["엉덩이단면"], 37.5)
        conds = parse_conditions({"총장": {"min": 103}, "허벅지단면": {"min": 24, "max": 26}})
        self.assertEqual([h["size"] for h in match_product(t, conds)], ["2SIZE"])

    def test_match(self):
        conds = parse_conditions({"총장": {"min": 101, "max": 104}, "허리단면": {"min": "", "max": 41}, "밑위": {}})
        self.assertEqual(set(conds), {"총장", "허리단면"})
        table = musinsa.parse_actual_size(SIZES["1"])
        self.assertEqual([h["size"] for h in match_product(table, conds)], ["M"])
        self.assertEqual([h["size"] for h in match_product(table, conds, tolerance=1)], ["S", "M"])

    def test_missing_measure_is_no_match(self):
        conds = parse_conditions({"밑위": {"min": 25}})
        self.assertEqual(match_product(musinsa.parse_actual_size(SIZES["1"]), conds), [])

    def test_find_end_to_end_and_cache(self):
        cache = Cache(":memory:")
        conds = parse_conditions({"허리단면": {"min": 38, "max": 39}})
        client = FakeClient()
        events = list(find(client, cache, conds, max_products=10))
        matches = [e for e in events if e["type"] == "match"]
        self.assertEqual([m["product"]["id"] for m in matches], ["1", "2"])
        self.assertEqual(matches[1]["sizes"][0]["size"], "30")
        self.assertFalse(any("/goods/3/" in u for u in client.calls))  # 품절은 실측 조회 안 함
        # 두 번째 검색은 캐시로 실측표를 다시 요청하지 않음
        client2 = FakeClient()
        list(find(client2, cache, conds, max_products=10))
        self.assertFalse(any("actual-size" in u for u in client2.calls))
        self.assertEqual(events[-1]["type"], "done")
        # 2페이지는 응답의 nextPageUrl을 그대로 따라간다
        self.assertTrue(any("hmacId=x" in u for u in client.calls))
        self.assertTrue(any("/goods/4/actual-size" in u for u in client.calls))

    def test_blocked_stops(self):
        import urllib.error

        class Blocked(FakeClient):
            def get_json(self, url, delay=None):
                if "actual-size" in url:
                    self.calls.append(url)
                    raise urllib.error.HTTPError(url, 403, "Forbidden", {}, None)
                return super().get_json(url)

        c = Blocked()
        events = list(find(c, Cache(":memory:"), parse_conditions({"총장": {"min": 1}}), max_products=10))
        self.assertEqual(sum("actual-size" in u for u in c.calls), 1)
        self.assertIn("HTTP 403", [e for e in events if e["type"] == "error"][0]["message"])


if __name__ == "__main__":
    unittest.main()
