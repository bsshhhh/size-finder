"""쇼핑몰마다 다른 치수 이름을 하나의 표준 이름으로 맞춘다."""
import re

# 표준 이름 -> 쇼핑몰에서 쓰는 별칭들 (공백 제거 후 비교)
ALIASES = {
    "총장": ["총장", "총기장", "기장", "총길이", "바지길이", "length"],
    "허리단면": ["허리단면", "허리", "허리둘레/2", "waist"],
    "엉덩이단면": ["엉덩이단면", "엉덩이", "힙단면", "힙", "hip"],
    "허벅지단면": ["허벅지단면", "허벅지", "thigh"],
    "밑위": ["밑위", "밑위길이", "앞밑위", "rise"],
    "밑단단면": ["밑단단면", "밑단", "밑단폭", "hem"],
    "어깨너비": ["어깨너비", "어깨", "어깨단면", "shoulder"],
    "가슴단면": ["가슴단면", "가슴", "chest"],
    "소매길이": ["소매길이", "소매기장", "화장", "sleeve"],
}

PANTS = ["총장", "허리단면", "엉덩이단면", "허벅지단면", "밑위", "밑단단면"]

_lookup = {}
for std, names in ALIASES.items():
    for n in names:
        _lookup[re.sub(r"\s+", "", n).lower()] = std


def normalize(name: str) -> str:
    key = re.sub(r"\s+", "", name or "").lower()
    key = re.sub(r"\(.*?\)", "", key)  # "총장(cm)" 같은 괄호 제거
    return _lookup.get(key, (name or "").strip())
