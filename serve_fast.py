#!/usr/bin/env python3
import gzip
import os
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

ROOT = "/Users/leeyto/Desktop/papertrails-moses"
COMPRESS_EXTS = {".html", ".js", ".json", ".css", ".svg", ".txt"}


class FastStaticHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=ROOT, **kwargs)

    def end_headers(self):
        path = self.path.split("?", 1)[0]
        if path.startswith("/assets/") or path.startswith("/vendor/"):
            self.send_header("Cache-Control", "public, max-age=86400")
        else:
            self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path == "/":
            path = "/index.html"
        rel = path.lstrip("/")
        full = os.path.realpath(os.path.join(ROOT, rel))
        ext = os.path.splitext(full)[1].lower()
        accepts_gzip = "gzip" in self.headers.get("Accept-Encoding", "")

        if accepts_gzip and ext in COMPRESS_EXTS and full.startswith(ROOT) and os.path.isfile(full):
            with open(full, "rb") as f:
                raw = f.read()
            gz = gzip.compress(raw, compresslevel=6)
            self.send_response(200)
            self.send_header("Content-Type", self.guess_type(full))
            self.send_header("Content-Encoding", "gzip")
            self.send_header("Vary", "Accept-Encoding")
            self.send_header("Content-Length", str(len(gz)))
            self.end_headers()
            self.wfile.write(gz)
            return

        super().do_GET()

    def log_message(self, format, *args):
        pass


if __name__ == "__main__":
    server = ThreadingHTTPServer(("127.0.0.1", 8082), FastStaticHandler)
    print("Serving fast gzip+cached HTTP on http://127.0.0.1:8082/", flush=True)
    server.serve_forever()
