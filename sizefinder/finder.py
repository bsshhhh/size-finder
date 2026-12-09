"""검색어로 상품을 모으고, 실측표를 받아 조건에 맞는 상품만 골라낸다."""
from .match import match_product
from .sources import SOURCES


def find(client, cache, conds: dict, keyword: str = "", sources=("musinsa",), category: str = "pants",
         gender: str = "A", max_products: int = 60, tolerance: float = 0.0, include_sold_out: bool = False):
    """결과를 하나씩 yield 해서 화면에 바로 보여줄 수 있게 한다."""
    for src_key in sources:
        src = SOURCES[src_key]
        page, seen = 1, 0
        while seen < max_products:
            products = src.search(client, keyword=keyword, category=category, gender=gender, page=page)
            if not products:
                break
            for p in products:
                if seen >= max_products:
                    break
                seen += 1
                if p["soldOut"] and not include_sold_out:
                    yield {"type": "progress", "source": src_key, "checked": seen}
                    continue
                key = f"{src_key}:{p['id']}"
                table = cache.get(key)
                if table is None:
                    try:
                        table = src.actual_size(client, p["id"])
                    except Exception as e:  # 한 상품 실패로 전체가 멈추지 않게
                        yield {"type": "error", "source": src_key, "message": f"{p['id']}: {e}"}
                        continue
                    cache.put(key, table)
                hits = match_product(table, conds, tolerance) if table else []
                yield {"type": "progress", "source": src_key, "checked": seen, "hasSize": bool(table)}
                if hits:
                    yield {"type": "match", "product": {**p, "sourceName": src.NAME}, "sizes": hits}
            page += 1
    yield {"type": "done"}
