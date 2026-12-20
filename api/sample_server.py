"""Loopback-only sample server. Accepts invented example requests only."""

import json
from collections.abc import Callable
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlsplit

from api import samples

ROUTES: dict[str, Callable[[], object]] = {
    "/api/example": samples.example,
    f"/api/checks/{samples.CHECK_ID}/progress": samples.progress,
    f"/api/checks/{samples.CHECK_ID}": samples.result,
    "/api/cases": lambda: [samples.case_summary()],
    f"/api/cases/{samples.CASE_ID}": samples.case_record,
}
MAX_BODY_BYTES = 1024


class SampleHandler(BaseHTTPRequestHandler):
    def reply(self, status: HTTPStatus, payload: object) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        route = ROUTES.get(urlsplit(self.path).path)
        if route is None:
            self.reply(HTTPStatus.NOT_FOUND, {"error": "not_found"})
            return
        self.reply(HTTPStatus.OK, route())

    def do_POST(self) -> None:
        if urlsplit(self.path).path != "/api/checks":
            self.reply(HTTPStatus.NOT_FOUND, {"error": "not_found"})
            return
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= MAX_BODY_BYTES:
                raise ValueError("invalid sample request size")
            payload = json.loads(self.rfile.read(size))
        except (ValueError, UnicodeError):
            self.reply(HTTPStatus.BAD_REQUEST, {"error": "invalid_sample_request"})
            return
        if payload != {"kind": "example"}:
            self.reply(HTTPStatus.UNPROCESSABLE_ENTITY, {"error": "reader_not_connected"})
            return
        self.reply(HTTPStatus.CREATED, samples.start_check())


if __name__ == "__main__":
    with HTTPServer(("127.0.0.1", 8765), SampleHandler) as server:
        server.serve_forever()
