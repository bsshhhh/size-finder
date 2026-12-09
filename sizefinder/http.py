"""요청 간격을 지키는 작은 HTTP 클라이언트 (표준 라이브러리만 사용)."""
import json
import time
import urllib.request
import urllib.error

UA = "Mozilla/5.0 (personal size-finder; low volume)"


class Client:
    def __init__(self, delay: float = 0.7, timeout: float = 15):
        self.delay = delay
        self.timeout = timeout
        self._last = 0.0

    def get_json(self, url: str, headers: dict | None = None, retries: int = 2):
        for attempt in range(retries + 1):
            wait = self._last + self.delay - time.time()
            if wait > 0:
                time.sleep(wait)
            self._last = time.time()
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json", **(headers or {})})
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as r:
                    return json.loads(r.read().decode("utf-8"))
            except urllib.error.HTTPError as e:
                if e.code in (429, 503) and attempt < retries:
                    time.sleep(5 * (attempt + 1))  # 막히면 천천히 물러난다
                    continue
                if e.code == 404:
                    return None
                raise
        return None
