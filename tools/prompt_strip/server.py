"""Loopback browser interface for the prompt editor."""

import json
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from rewrite import MAX_PROMPT_BYTES, RewriteError, strip_character_details

HOST = "127.0.0.1"
PORT = 8792
AUTHORITY = f"{HOST}:{PORT}"
ORIGIN = f"http://{AUTHORITY}"
# JSON escaping can expand a single input byte to six bytes.
MAX_REQUEST_BYTES = 6 * MAX_PROMPT_BYTES + 128
WEB = Path(__file__).with_name("web")
ASSETS = {
    "/": ("index.html", "text/html"),
    "/editor.css": ("editor.css", "text/css"),
    "/editor.js": ("editor.js", "text/javascript"),
}


class PromptEditor(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def send_content(self, status, mime_type, data):
        self.send_response(status)
        self.send_header("Content-Type", f"{mime_type}; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Content-Security-Policy", "default-src 'self'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(data)

    def send_json(self, status, payload):
        self.send_content(status, "application/json", json.dumps(payload).encode("utf-8"))

    def do_GET(self):
        if self.headers.get("Host") != AUTHORITY:
            self.send_error(HTTPStatus.FORBIDDEN)
            return
        if self.path == "/health":
            self.send_json(HTTPStatus.OK, {"app": "comfy-prompt-strip"})
            return
        if self.path == "/favicon.ico":
            self.send_content(HTTPStatus.OK, "image/x-icon", b"")
            return
        if self.path not in ASSETS:
            self.send_error(HTTPStatus.NOT_FOUND)
            return

        filename, mime_type = ASSETS[self.path]
        self.send_content(HTTPStatus.OK, mime_type, (WEB / filename).read_bytes())

    def do_POST(self):
        if self.headers.get("Host") != AUTHORITY or self.headers.get("Origin") != ORIGIN:
            self.send_error(HTTPStatus.FORBIDDEN)
            return
        if self.path != "/strip":
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        if self.headers.get_content_type() != "application/json":
            self.send_error(HTTPStatus.UNSUPPORTED_MEDIA_TYPE)
            return

        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= MAX_REQUEST_BYTES:
                raise ValueError
            self.connection.settimeout(10)
            body = self.rfile.read(size)
            self.connection.settimeout(None)
            if len(body) != size:
                raise ValueError
            request = json.loads(body.decode("utf-8"))
            prompt = request["prompt"]
            if not isinstance(prompt, str):
                raise ValueError
        except (TimeoutError, ValueError, TypeError, KeyError, RecursionError):
            self.send_json(HTTPStatus.BAD_REQUEST, {"error": "Paste a valid text prompt and try again."})
            return

        try:
            result = strip_character_details(prompt)
        except ValueError as exc:
            self.send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
        except RewriteError as exc:
            self.send_json(HTTPStatus.BAD_GATEWAY, {"error": str(exc)})
        else:
            self.send_json(HTTPStatus.OK, {"prompt": result})


if __name__ == "__main__":
    with ThreadingHTTPServer((HOST, PORT), PromptEditor) as server:
        server.serve_forever()
