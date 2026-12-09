"""29CM: 검색 결과 + 상품 상세.

실측표를 찾는 순서 (싼 방법부터):
1. 상품 상세의 itemSizeCharts (판매자가 입력한 구조화된 실측표, 비용 없음)
2. 상세 설명 글에 적힌 실측표 → Claude가 읽음 (저렴)
3. 상세 이미지 속 실측표 → Claude가 이미지를 읽음 (상품당 수십 원~백 원대)
"""
import html
import re
import urllib.parse

from .. import ai_reader

NAME = "29CM"
SEARCH_URL = "https://search-api.29cm.co.kr/api/v4/products/search"
DETAIL_URL = "https://bff-api.29cm.co.kr/api/v5/product-detail/{no}"
IMAGE_HOST = "https://img.29cm.co.kr"
DETAIL_DELAY = 1.5

# itemSizeCharts 필드 → 표준 치수 이름 (바지에서 shirtLength는 총장)
FIELDS = {
    "shirtLength": "총장", "waistWidth": "허리단면", "hipsWidth": "엉덩이단면", "thighWidth": "허벅지단면",
    "crotchLength": "밑위", "hemWidth": "밑단단면", "chestWidth": "가슴단면", "shoulderWidth": "어깨너비",
    "sleeveLength": "소매길이",
}
CATEGORY_NAMES = {"pants": {"바지", "팬츠", "하의"}}


def search(client, keyword: str = "", category: str = "pants", gender: str = "A", next_url: str | None = None, **_):
    """29CM 검색은 페이지를 넘겨도 같은 결과(최대 48개)를 줘서 한 번만 가져온다."""
    if next_url:
        return [], None
    q = keyword or "바지"
    data = client.get_json(f"{SEARCH_URL}?{urllib.parse.urlencode({'keyword': q, 'page': 0, 'size': 100})}")
    return parse_list(data, category), None


def _in_category(p: dict, category: str) -> bool:
    names = CATEGORY_NAMES.get(category)
    if not names:
        return True
    cats = p.get("frontCategoryInfo") or []
    return any(c.get("categoryMediumName") in names or c.get("categorySmallName") in names for c in cats)


def parse_list(data, category: str = "pants") -> list[dict]:
    out = []
    for p in ((data or {}).get("data") or {}).get("products") or []:
        if not p.get("itemNo") or not _in_category(p, category):
            continue
        img = p.get("imageUrl") or ""
        out.append({
            "source": "29cm",
            "id": str(p["itemNo"]),
            "name": p.get("itemName", ""),
            "brand": p.get("frontBrandNameKor") or p.get("frontBrandNameEng", ""),
            "price": p.get("lastSalePrice") or p.get("consumerPrice"),
            "image": img if img.startswith("http") else IMAGE_HOST + img,
            "url": f"https://www.29cm.co.kr/products/{p['itemNo']}",
            "soldOut": bool(p.get("isSoldOut", False)),
        })
    return out


def size_chart_table(charts: list) -> dict:
    table = {}
    for c in charts or []:
        row = {}
        for field, std in FIELDS.items():
            try:
                v = float(c.get(field))
            except (TypeError, ValueError):
                continue
            if v > 0:
                row[std] = v
        if row:
            table[c.get("sizeTypeText") or str(len(table) + 1)] = row
    return table


def description_text(desc: str) -> str:
    text = re.sub(r"<(br|/p|/div|/tr|/li)[^>]*>", "\n", desc or "", flags=re.I)
    text = re.sub(r"</t[dh]>", " | ", text, flags=re.I)
    text = html.unescape(re.sub(r"<[^>]+>", "", text))
    return re.sub(r"\n\s*\n+", "\n", text).strip()


def description_images(desc: str) -> list[str]:
    urls = re.findall(r"<img[^>]+src=[\"']([^\"']+)", desc or "", flags=re.I)
    return [("https:" + u) if u.startswith("//") else u for u in urls if u.startswith(("http", "//"))]


SIZE_WORDS = re.compile(r"(총장|총기장|허리|밑위|허벅지|밑단|엉덩이|힙)")


def actual_size(client, product_id: str, use_ai: bool = True):
    """(실측표, 읽은 방법)을 돌려준다. 방법: chart | ai-text | ai-image | none"""
    d = ((client.get_json(DETAIL_URL.format(no=product_id), delay=DETAIL_DELAY) or {}).get("data")) or {}
    table = size_chart_table(d.get("itemSizeCharts"))
    if table:
        return table, "chart"
    if not use_ai:
        return {}, "none"
    desc = d.get("itemDescriptions") if isinstance(d.get("itemDescriptions"), str) else ""
    text = description_text(desc)
    if len(SIZE_WORDS.findall(text)) >= 2 and re.search(r"\d", text):
        table = ai_reader.read_from_text(text)
        if table:
            return table, "ai-text"
    imgs = description_images(desc)
    if imgs:
        table = ai_reader.read_from_images(imgs)
        if table:
            return table, "ai-image"
    return {}, "none"
