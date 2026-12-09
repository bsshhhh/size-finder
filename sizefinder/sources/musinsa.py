"""무신사: 상품 목록(plp) + 상품별 실측표(actual-size).

둘 다 무신사 웹이 내부적으로 쓰는 비공식 API라서 예고 없이 바뀔 수 있다.
개인용으로 적은 양만 천천히 조회한다.
"""
import urllib.parse

NAME = "무신사"
CATEGORIES = {"pants": "003"}  # 바지
LIST_URLS = [
    "https://api.musinsa.com/api2/dp/v2/plp/goods",
    "https://api.musinsa.com/api2/dp/v1/plp/goods",
]
SIZE_URLS = [
    "https://goods-detail.musinsa.com/api2/goods/{no}/actual-size",
    "https://goods-detail.musinsa.com/api2/goods/{no}/v2/actual-size",
]


def search(client, keyword: str = "", category: str = "pants", gender: str = "A", page: int = 1, size: int = 60):
    params = {
        "gf": gender,
        "sortCode": "POPULAR",
        "page": page,
        "size": size,
        "caller": "SEARCH" if keyword else "CATEGORY",
    }
    if keyword:
        params["keyword"] = keyword
    if category in CATEGORIES:
        params["category"] = CATEGORIES[category]
    qs = urllib.parse.urlencode(params)
    for base in LIST_URLS:
        data = client.get_json(f"{base}?{qs}")
        items = parse_list(data)
        if items:
            return items
    return []


def parse_list(data) -> list[dict]:
    items = ((data or {}).get("data") or {}).get("list") or []
    out = []
    for it in items:
        no = it.get("goodsNo")
        if not no:
            continue
        out.append({
            "source": "musinsa",
            "id": str(no),
            "name": it.get("goodsName", ""),
            "brand": it.get("brandName") or it.get("brand", ""),
            "price": it.get("price") or it.get("normalPrice"),
            "image": it.get("thumbnail", ""),
            "url": it.get("goodsLinkUrl") or f"https://www.musinsa.com/products/{no}",
            "soldOut": bool(it.get("isSoldOut", False)),
        })
    return out


def actual_size(client, product_id: str) -> dict:
    for tmpl in SIZE_URLS:
        table = parse_actual_size(client.get_json(tmpl.format(no=product_id)))
        if table:
            return table
    return {}


def parse_actual_size(data) -> dict:
    """{"data": {"sizes": [{"name": "30", "items": [{"name": "총장", "value": 101}]}]}}
    -> {"30": {"총장": 101.0}}"""
    d = (data or {}).get("data")
    if not isinstance(d, dict):
        return {}
    table = {}
    for s in d.get("sizes") or []:
        row = {}
        for item in s.get("items") or []:
            try:
                v = float(item.get("value"))
            except (TypeError, ValueError):
                continue
            if v > 0:
                row[item.get("name", "")] = v
        if row:
            table[str(s.get("name", ""))] = row
    return table
