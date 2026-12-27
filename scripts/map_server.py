#!/usr/bin/env python3
"""技能地图本地服务：静态文件 + 跨浏览器置顶持久化（pins.json）。"""
import argparse
import json
import os
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

SKILL_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def make_handler(root, pins_file):
    class Handler(SimpleHTTPRequestHandler):
        def __init__(self, *a, **kw):
            super().__init__(*a, directory=root, **kw)

        def log_message(self, fmt, *args):
            pass

        def _cors_ok(self):
            origin = self.headers.get("Origin")
            if not origin or origin == "null":
                return True
            return origin.startswith("http://127.0.0.1:") or origin.startswith("http://localhost:")

        def _send_json(self, obj, code=200):
            body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.end_headers()
            self.wfile.write(body)

        def _read_pins(self):
            try:
                data = json.load(open(pins_file, encoding="utf-8"))
                seq = data.get("pins") if isinstance(data, dict) else data
                return [str(x) for x in seq] if isinstance(seq, list) else []
            except (OSError, ValueError):
                return []

        def do_OPTIONS(self):
            if self.path.split("?")[0] == "/api/pins":
                self._send_json({"ok": True})
            else:
                self.send_error(404)

        def do_GET(self):
            if self.path.split("?")[0] == "/api/pins":
                self._send_json({"pins": self._read_pins()})
                return
            super().do_GET()

        def do_POST(self):
            if self.path.split("?")[0] != "/api/pins":
                self.send_error(404)
                return
            if not self._cors_ok():
                self._send_json({"ok": False, "error": "origin not allowed"}, 403)
                return
            try:
                n = int(self.headers.get("Content-Length", "0"))
                payload = json.loads(self.rfile.read(n).decode("utf-8"))
                seq = payload.get("pins") if isinstance(payload, dict) else payload
                if not isinstance(seq, list):
                    raise ValueError("pins must be a list")
                pins = [str(x) for x in seq]
                tmp = pins_file + ".tmp"
                with open(tmp, "w", encoding="utf-8") as f:
                    json.dump({"pins": pins}, f, ensure_ascii=False, indent=2)
                os.replace(tmp, pins_file)
                self._send_json({"ok": True, "pins": pins})
            except Exception as e:
                self._send_json({"ok": False, "error": str(e)}, 400)

    return Handler


def main():
    ap = argparse.ArgumentParser(description="技能地图本地服务（含跨浏览器置顶）")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--root", default="F:/WorkBuddy/技能安装")
    ap.add_argument("--pins", default=os.path.join(SKILL_ROOT, "pins.json"))
    a = ap.parse_args()
    os.makedirs(os.path.dirname(a.pins), exist_ok=True)
    srv = ThreadingHTTPServer(("127.0.0.1", a.port), make_handler(a.root, a.pins))
    print(f"skill-map: http://127.0.0.1:{a.port}/技能地图.html | pins={a.pins}", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
