"""상세페이지(글 또는 이미지)에 있는 실측표를 Claude로 읽어 온다.

- 필요한 것: `pip install anthropic pillow`, 그리고 `ant auth login` 또는 ANTHROPIC_API_KEY
- 모델은 SIZEFINDER_MODEL 환경변수로 바꿀 수 있다 (기본: claude-opus-5-5)
- 호출마다 비용이 든다. 결과는 캐시에 저장해 같은 상품은 다시 읽지 않는다.
"""
import base64
import io
import json
import os
import urllib.request

MODEL = os.environ.get("SIZEFINDER_MODEL", "claude-opus-5-5")
TILE_W, TILE_H = 800, 1500   # 긴 상세 이미지를 이 크기 조각으로 자른다
MAX_TILES = 24               # 상품당 최대 조각 수 (비용 상한)
MAX_IMAGES = 60

SCHEMA = {
    "type": "object",
    "properties": {
        "found": {"type": "boolean"},
        "sizes": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "measures": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {"name": {"type": "string"}, "cm": {"type": "number"}},
                            "required": ["name", "cm"],
                            "additionalProperties": False,
                        },
                    },
                },
                "required": ["name", "measures"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["found", "sizes"],
    "additionalProperties": False,
}

PROMPT = """아래는 한국 쇼핑몰 의류 상품의 상세페이지 내용입니다. 이 상품의 실측 사이즈표(사이즈별 실제 옷 치수)를 찾아 JSON으로 옮겨 주세요.

규칙:
- 사이즈 이름(S, M, 1, 28 등)별로, 표에 있는 치수를 cm 숫자로 적어 주세요.
- 치수 이름은 가능하면 다음 표준 이름으로 바꿔 주세요: 총장, 허리단면, 엉덩이단면, 허벅지단면, 밑위, 밑단단면, 어깨너비, 가슴단면, 소매길이. 해당하지 않으면 표에 적힌 이름 그대로 쓰세요.
- '둘레'로 적힌 값은 2로 나눠 '단면'으로 바꾸고, 인치(inch) 값은 2.54를 곱해 cm로 바꿔 주세요.
- 모델 착용 정보, 권장 체형, 사이즈 변환표(KR/US 등)는 실측표가 아니므로 넣지 마세요.
- 기장 선택 상품처럼 표가 여러 개면 사이즈 이름에 구분을 붙여 주세요 (예: "S 숏", "S 롱").
- 실측표가 없으면 found=false, sizes=[] 로 답하세요. 숫자를 추측하지 마세요."""


class AIUnavailable(Exception):
    pass


_client = None


def _get_client():
    global _client
    if _client is None:
        try:
            import anthropic
        except ImportError:
            raise AIUnavailable("anthropic 패키지가 없어요. `pip install anthropic pillow` 를 실행해 주세요.")
        _client = anthropic.Anthropic()
    return _client


calls = 0  # 지금까지 Claude를 부른 횟수 (비용 집계용)


def _ask(content: list) -> dict:
    global calls
    import anthropic
    client = _get_client()
    calls += 1
    try:
        resp = client.beta.messages.create(
            model=MODEL,
            max_tokens=8000,
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            output_config={"effort": "medium", "format": {"type": "json_schema", "schema": SCHEMA}},
            messages=[{"role": "user", "content": content}],
        )
    except anthropic.AuthenticationError:
        raise AIUnavailable("Claude API 인증이 안 돼요. `ant auth login` 을 하거나 ANTHROPIC_API_KEY 를 설정해 주세요.")
    except anthropic.PermissionDeniedError as e:
        raise AIUnavailable(f"Claude API 권한 오류: {e.message}")
    if resp.stop_reason in ("refusal", "max_tokens"):
        return {}
    text = next((b.text for b in resp.content if b.type == "text"), "")
    return to_table(json.loads(text or "{}"))


def to_table(data: dict) -> dict:
    if not data.get("found"):
        return {}
    table = {}
    for s in data.get("sizes", []):
        row = {m["name"]: float(m["cm"]) for m in s.get("measures", []) if m.get("cm", 0) > 0}
        if row:
            table[s["name"]] = row
    return table


def read_from_text(text: str) -> dict:
    return _ask([{"type": "text", "text": f"{PROMPT}\n\n<상세페이지_글>\n{text[:20000]}\n</상세페이지_글>"}])


def _fetch(url: str) -> bytes | None:
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (personal size-finder)"})
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.read(15_000_000)
    except Exception:
        return None


def image_tiles(urls: list[str]) -> list[bytes]:
    """상세 이미지를 받아 폭 800px로 줄이고 세로로 잘라 JPEG 조각 목록을 만든다."""
    try:
        from PIL import Image
    except ImportError:
        raise AIUnavailable("pillow 패키지가 없어요. `pip install anthropic pillow` 를 실행해 주세요.")
    tiles = []
    for url in urls[:MAX_IMAGES]:
        raw = _fetch(url)
        if not raw:
            continue
        try:
            im = Image.open(io.BytesIO(raw))
            im.seek(0)
            im = im.convert("RGB")
        except Exception:
            continue
        if im.width < 300 or im.height < 150:  # 아이콘, 구분선 등은 건너뛴다
            continue
        if im.width > TILE_W:
            im = im.resize((TILE_W, round(im.height * TILE_W / im.width)))
        for top in range(0, im.height, TILE_H):
            buf = io.BytesIO()
            im.crop((0, top, im.width, min(top + TILE_H, im.height))).save(buf, "JPEG", quality=85)
            tiles.append(buf.getvalue())
    # 실측표는 보통 상세페이지 아래쪽에 있어서, 너무 많으면 뒤쪽 조각을 남긴다
    return tiles[-MAX_TILES:]


def read_from_images(urls: list[str]) -> dict:
    tiles = image_tiles(urls)
    if not tiles:
        return {}
    content = [{"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                             "data": base64.b64encode(t).decode()}} for t in tiles]
    content.append({"type": "text", "text": PROMPT + "\n\n위 이미지들은 상세페이지를 위에서 아래 순서로 자른 것입니다."})
    return _ask(content)
