#!/usr/bin/env python3
"""Runs Smart Screen on http://localhost:8081 and lets it fetch your Google Calendar link.
Start it in Termux with:  python ~/smartscreen/serve.py
(It replaces the old 'python -m http.server 8081' command. Only this phone can reach it.)"""
import glob, os, shutil, subprocess, sys, tempfile, urllib.parse, urllib.request
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

ROOT = os.path.dirname(os.path.abspath(__file__))
PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8081
# Only Google Calendar addresses can be fetched. SMARTSCREEN_ALLOW is for testing.
ALLOWED = {"calendar.google.com", "www.google.com"} | set(filter(None, os.environ.get("SMARTSCREEN_ALLOW", "").split(",")))

class H(SimpleHTTPRequestHandler):
    def __init__(self, *a, **k):
        super().__init__(*a, directory=ROOT, **k)

    def end_headers(self):
        self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def _fail(self, code, msg):
        b = msg.encode()
        self.send_response(code)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        if not self.path.startswith("/ics?"):
            return super().do_GET()
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
        url = (q.get("url") or [""])[0]
        u = urllib.parse.urlsplit(url)
        if u.scheme not in ("https", "http") or u.netloc not in ALLOWED:
            return self._fail(403, "Only Google Calendar links are allowed")
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "SmartScreen/1.0"})
            with urllib.request.urlopen(req, timeout=25) as r:
                data = r.read()
        except Exception as e:
            return self._fail(502, "Couldn't fetch the calendar: " + str(e))
        self.send_response(200)
        self.send_header("Content-Type", "text/calendar; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        if not self.path.startswith("/heic"):
            return self._fail(404, "Not found")
        try:
            n = int(self.headers.get("Content-Length", "0"))
            data = self.rfile.read(n)
        except Exception as e:
            return self._fail(400, str(e))
        with tempfile.TemporaryDirectory() as d:
            src, out = os.path.join(d, "in.heic"), os.path.join(d, "out.jpg")
            with open(src, "wb") as f:
                f.write(data)
            tries = [
                ["heif-convert", "-q", "90", src, out],
                ["magick", src + "[0]", "-auto-orient", "-quality", "90", out],
                ["convert", src + "[0]", "-auto-orient", "-quality", "90", out],
                ["ffmpeg", "-y", "-loglevel", "error", "-i", src, "-frames:v", "1", out],
            ]
            found = False
            for cmd in tries:
                if not shutil.which(cmd[0]):
                    continue
                found = True
                try:
                    subprocess.run(cmd, capture_output=True, timeout=90)
                except Exception:
                    continue
                hits = [out] if os.path.exists(out) else sorted(glob.glob(os.path.join(d, "out*.jpg")))
                if hits:
                    with open(hits[0], "rb") as f:
                        jpg = f.read()
                    self.send_response(200)
                    self.send_header("Content-Type", "image/jpeg")
                    self.send_header("Content-Length", str(len(jpg)))
                    self.end_headers()
                    self.wfile.write(jpg)
                    return
            self._fail(422, "No converter worked. In Termux run: pkg install imagemagick libheif" if not found else "The converter couldn't read this picture")

    def log_message(self, *a):
        pass

if __name__ == "__main__":
    print(f"Smart Screen is running at http://localhost:{PORT}  (leave this window open, Ctrl+C to stop)")
    ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()
