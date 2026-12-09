"""로컬 웹앱 실행: python app.py  →  http://localhost:8765"""
import json
import sys
import urllib.parse
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path

from sizefinder.cache import Cache
from sizefinder.finder import find
from sizefinder.http import Client
from sizefinder.match import parse_conditions

ROOT = Path(__file__).parent
STATIC = ROOT / "static"
cache = Cache(ROOT / "cache.sqlite3")


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        url = urllib.parse.urlparse(self.path)
        if url.path == "/":
            return self._file(STATIC / "index.html", "text/html; charset=utf-8")
        if url.path == "/api/search":
            return self._search(urllib.parse.parse_qs(url.query))
        self.send_error(404)

    def _file(self, path, ctype):
        body = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _search(self, q):
        get = lambda k, d="": q.get(k, [d])[0]
        conds = parse_conditions(json.loads(get("conds", "{}")))
        sources = [s for s in get("sources", "musinsa").split(",") if s]
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        client = Client(delay=0.7)
        try:
            for ev in find(client, cache, conds, keyword=get("keyword"), sources=sources,
                           gender=get("gender", "A"), max_products=min(int(get("max", "60")), 300),
                           tolerance=float(get("tol", "0") or 0),
                           include_sold_out=get("soldout") == "1",
                           use_ai=get("ai", "1") == "1", max_ai_reads=min(int(get("maxai", "20")), 100)):
                self.wfile.write(f"data: {json.dumps(ev, ensure_ascii=False)}\n\n".encode())
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError):
            pass  # 사용자가 검색을 멈춤
        except Exception as e:
            msg = {"type": "error", "message": str(e)}
            self.wfile.write(f"data: {json.dumps(msg, ensure_ascii=False)}\n\n".encode())


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
    print(f"http://localhost:{port} 에서 열려 있어요. 끄려면 Ctrl+C")
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
