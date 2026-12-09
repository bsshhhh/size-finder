"""검색어로 상품을 모으고, 실측표를 받아 조건에 맞는 상품만 골라낸다."""
import urllib.error

from .match import match_product
from .sources import SOURCES


def find(client, cache, conds: dict, keyword: str = "", sources=("musinsa",), category: str = "pants",
         gender: str = "A", max_products: int = 60, tolerance: float = 0.0, include_sold_out: bool = False):
    """결과를 하나씩 yield 해서 화면에 바로 보여줄 수 있게 한다."""
    for src_key in sources:
        src = SOURCES[src_key]
        seen, next_url, first, blocked = 0, None, True, False
        while seen < max_products and (first or next_url) and not blocked:
            try:
                products, next_url = src.search(client, keyword=keyword, category=category, gender=gender,
                                                next_url=next_url)
            except Exception as e:
                yield {"type": "error", "source": src_key, "message": f"{src.NAME} 상품 목록을 못 가져왔어요: {e}"}
                break
            first = False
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
                    except urllib.error.HTTPError as e:
                        if e.code in (401, 403, 429):  # 막혔으면 더 요청하지 않고 멈춘다
                            yield {"type": "error", "source": src_key, "message": f"{src.NAME}가 요청을 막았어요 (HTTP {e.code}). 잠시 뒤 다시 시도해 주세요."}
                            blocked = True
                            break
                        yield {"type": "error", "source": src_key, "message": f"{p['id']}: {e}"}
                        continue
                    except Exception as e:  # 한 상품 실패로 전체가 멈추지 않게
                        yield {"type": "error", "source": src_key, "message": f"{p['id']}: {e}"}
                        continue
                    cache.put(key, table)
                hits = match_product(table, conds, tolerance) if table else []
                yield {"type": "progress", "source": src_key, "checked": seen, "hasSize": bool(table)}
                if hits:
                    yield {"type": "match", "product": {**p, "sourceName": src.NAME}, "sizes": hits}
    yield {"type": "done"}
