import io
import unittest
from unittest import mock

from sizefinder import ai_reader
from sizefinder.cache import Cache
from sizefinder.finder import find
from sizefinder.match import parse_conditions
from sizefinder.sources import cm29

# 2026-12-09 29CM 실제 응답에서 가져온 itemSizeCharts 일부
CHARTS = [
    {"crotchLength": "25.5", "hemWidth": None, "hipsWidth": "45.0", "shirtLength": "80.0", "sizeTypeText": "XS",
     "thighWidth": "27.5", "waistWidth": "33.5", "chestWidth": None},
    {"crotchLength": "26.0", "hemWidth": None, "hipsWidth": "47.0", "shirtLength": "80.5", "sizeTypeText": "S",
     "thighWidth": "28.5", "waistWidth": "35.5", "chestWidth": None},
]

SEARCH = {"result": "SUCCESS", "data": {"products": [
    {"itemNo": 1, "itemName": "차트 있는 바지", "frontBrandNameKor": "A", "lastSalePrice": 50000, "imageUrl": "/item/a.jpg",
     "isSoldOut": False, "frontCategoryInfo": [{"categoryMediumName": "바지", "categorySmallName": "데님"}]},
    {"itemNo": 2, "itemName": "글로 된 실측표", "frontBrandNameKor": "B", "consumerPrice": 60000, "imageUrl": "/item/b.jpg",
     "isSoldOut": False, "frontCategoryInfo": [{"categoryMediumName": "바지", "categorySmallName": "슬랙스"}]},
    {"itemNo": 3, "itemName": "이미지 실측표", "frontBrandNameKor": "C", "consumerPrice": 70000, "imageUrl": "/item/c.jpg",
     "isSoldOut": False, "frontCategoryInfo": [{"categoryMediumName": "단독", "categorySmallName": "하의"}]},
    {"itemNo": 9, "itemName": "재킷", "frontBrandNameKor": "D", "consumerPrice": 1, "imageUrl": "/item/d.jpg",
     "isSoldOut": False, "frontCategoryInfo": [{"categoryMediumName": "아우터", "categorySmallName": "재킷"}]},
]}}

DETAILS = {
    "1": {"data": {"itemSizeCharts": CHARTS, "itemDescriptions": "<img src=\"https://x/1.jpg\">"}},
    "2": {"data": {"itemSizeCharts": [], "itemDescriptions": "<p>사이즈</p><table><tr><td>S</td><td>총장 100</td><td>허리 36</td></tr></table>"}},
    "3": {"data": {"itemSizeCharts": [], "itemDescriptions": "<img src=\"//cdn.example/3a.jpg\"><img src=\"https://cdn.example/3b.jpg\">"}},
}


class FakeClient:
    def __init__(self):
        self.calls = []

    def get_json(self, url, delay=None):
        self.calls.append(url)
        if "search-api" in url:
            return SEARCH
        for no, body in DETAILS.items():
            if url.endswith(f"/product-detail/{no}"):
                return body
        return None


class Tests(unittest.TestCase):
    def test_parse_list_filters_category(self):
        items = cm29.parse_list(SEARCH)
        self.assertEqual([i["id"] for i in items], ["1", "2", "3"])
        self.assertEqual(items[0]["image"], "https://img.29cm.co.kr/item/a.jpg")
        self.assertEqual(items[1]["price"], 60000)

    def test_size_chart_table(self):
        t = cm29.size_chart_table(CHARTS)
        self.assertEqual(t["S"], {"총장": 80.5, "허리단면": 35.5, "엉덩이단면": 47.0, "허벅지단면": 28.5, "밑위": 26.0})

    def test_description_helpers(self):
        self.assertIn("총장 100", cm29.description_text(DETAILS["2"]["data"]["itemDescriptions"]))
        self.assertEqual(cm29.description_images(DETAILS["3"]["data"]["itemDescriptions"]),
                         ["https://cdn.example/3a.jpg", "https://cdn.example/3b.jpg"])

    def test_actual_size_order_and_ai_budget(self):
        text_tbl = {"S": {"총장": 100.0, "허리단면": 36.0}}
        img_tbl = {"M": {"총장": 102.0, "허리단면": 38.0}}

        def fake_text(_):
            ai_reader.calls += 1
            return text_tbl

        def fake_images(urls):
            ai_reader.calls += 1
            self.assertEqual(len(urls), 2)
            return img_tbl

        with mock.patch.object(ai_reader, "read_from_text", fake_text), \
             mock.patch.object(ai_reader, "read_from_images", fake_images):
            c = FakeClient()
            self.assertEqual(cm29.actual_size(c, "1"), (cm29.size_chart_table(CHARTS), "chart"))
            self.assertEqual(cm29.actual_size(c, "2"), (text_tbl, "ai-text"))
            self.assertEqual(cm29.actual_size(c, "3"), (img_tbl, "ai-image"))
            self.assertEqual(cm29.actual_size(c, "3", use_ai=False), ({}, "none"))

            cache = Cache(":memory:")
            conds = parse_conditions({"총장": {"min": 99, "max": 103}})
            ev = list(find(FakeClient(), cache, conds, sources=("29cm",), max_ai_reads=1))
            matches = [e for e in ev if e["type"] == "match"]
            self.assertEqual([(m["product"]["id"], m["method"]) for m in matches], [("2", "ai-text")])
            self.assertEqual(ev[-1]["aiReads"], 1)
            # 다음 검색에서 예산이 생기면 AI를 안 써본 상품만 다시 읽는다
            ev2 = list(find(FakeClient(), cache, conds, sources=("29cm",), max_ai_reads=5))
            self.assertEqual([(e["product"]["id"], e["method"]) for e in ev2 if e["type"] == "match"],
                             [("2", "ai-text"), ("3", "ai-image")])
            self.assertEqual(ev2[-1]["aiReads"], 1)

    def test_ai_unavailable_falls_back(self):
        def boom(_):
            raise ai_reader.AIUnavailable("키 없음")
        with mock.patch.object(ai_reader, "read_from_text", boom), \
             mock.patch.object(ai_reader, "read_from_images", boom):
            ev = list(find(FakeClient(), Cache(":memory:"), parse_conditions({"총장": {"min": 1}}), sources=("29cm",)))
        self.assertEqual([e["message"] for e in ev if e["type"] == "error"], ["키 없음"])
        self.assertEqual([e["product"]["id"] for e in ev if e["type"] == "match"], ["1"])


class ImageTiles(unittest.TestCase):
    def test_tiles(self):
        from PIL import Image

        def png(w, h):
            b = io.BytesIO()
            Image.new("RGB", (w, h), "white").save(b, "PNG")
            return b.getvalue()

        imgs = {"a": png(1600, 6000), "icon": png(50, 50), "b": png(700, 900)}
        with mock.patch.object(ai_reader, "_fetch", lambda u: imgs.get(u)):
            tiles = ai_reader.image_tiles(["a", "icon", "missing", "b"])
        # 1600x6000 → 800x3000 → 2조각, 700x900 → 1조각
        self.assertEqual(len(tiles), 3)
        self.assertEqual(Image.open(io.BytesIO(tiles[0])).size, (800, 1500))

    def test_to_table(self):
        self.assertEqual(ai_reader.to_table({"found": False, "sizes": []}), {})
        self.assertEqual(ai_reader.to_table({"found": True, "sizes": [
            {"name": "S", "measures": [{"name": "총장", "cm": 100}, {"name": "밑위", "cm": 0}]}]}), {"S": {"총장": 100.0}})


if __name__ == "__main__":
    unittest.main()
