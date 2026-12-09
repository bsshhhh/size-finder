"""무신사: 상품 목록(plp) + 상품별 실측표(actual-size).

둘 다 무신사 웹이 내부적으로 쓰는 비공식 API라서 예고 없이 바뀔 수 있다.
개인용으로 적은 양만 천천히 조회한다.
"""
import urllib.parse

NAME = "무신사"
CATEGORIES = {"pants": "003"}  # 바지
LIST_URL = "https://api.musinsa.com/api2/dp/v2/plp/goods"  # v1은 빈 목록을 준다 (2026-12 확인)
SIZE_URL = "https://goods-detail.musinsa.com/api2/goods/{no}/actual-size"
# 실측 API는 짧은 간격으로 7~8번 요청하면 차단된다 (2026-12-09 확인). 천천히 요청한다.
SIZE_DELAY = 3.0


def search(client, keyword: str = "", category: str = "pants", gender: str = "A", page: int = 1, size: int = 60,
           next_url: str | None = None, **_):
    """(상품 목록, 다음 페이지 주소)를 돌려준다.
    2페이지부터는 무신사가 응답에 넣어 주는 nextPageUrl을 그대로 따라간다."""
    if next_url:
        data = client.get_json(next_url)
        return parse_list(data), next_page_url(data)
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
    data = client.get_json(f"{LIST_URL}?{urllib.parse.urlencode(params)}")
    return parse_list(data), next_page_url(data)


def next_page_url(data) -> str | None:
    pag = ((data or {}).get("data") or {}).get("pagination") or {}
    return pag.get("nextPageUrl") if pag.get("hasNext") else None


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


def actual_size(client, product_id: str, use_ai: bool = True):
    """(실측표, 방법). 실측표가 없는 상품(일부 브랜드)은 data가 null이라 빈 dict를 돌려준다."""
    table = parse_actual_size(client.get_json(SIZE_URL.format(no=product_id), delay=SIZE_DELAY))
    return table, ("chart" if table else "none")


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
