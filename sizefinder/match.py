"""실측 조건 매칭."""
from .measures import normalize


def parse_conditions(raw: dict) -> dict:
    """{"총장": {"min": 100, "max": 104}, ...} 형태로 정리. 빈 값은 무시."""
    out = {}
    for name, rng in (raw or {}).items():
        lo, hi = rng.get("min"), rng.get("max")
        lo = float(lo) if lo not in (None, "") else None
        hi = float(hi) if hi not in (None, "") else None
        if lo is None and hi is None:
            continue
        out[normalize(name)] = (lo, hi)
    return out


def size_matches(measures: dict, conds: dict, tolerance: float = 0.0):
    """한 사이즈의 치수표가 조건을 모두 만족하면 (True, 상세)를 돌려준다.
    치수표에 없는 항목이 조건에 있으면 불일치로 본다."""
    norm = {normalize(k): v for k, v in measures.items()}
    detail = {}
    for name, (lo, hi) in conds.items():
        v = norm.get(name)
        if v is None:
            return False, {"missing": name}
        if lo is not None and v < lo - tolerance:
            return False, {}
        if hi is not None and v > hi + tolerance:
            return False, {}
        detail[name] = v
    return True, detail


def match_product(size_table: dict, conds: dict, tolerance: float = 0.0):
    """size_table: {"S": {"총장": 100, ...}, ...} -> 조건에 맞는 사이즈 목록."""
    hits = []
    for size_name, measures in size_table.items():
        ok, detail = size_matches(measures, conds, tolerance)
        if ok:
            hits.append({"size": size_name, "measures": {normalize(k): v for k, v in measures.items()}})
    return hits
