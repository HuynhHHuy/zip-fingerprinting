"""Local web demo server (standard library only, loopback only).

Uploads arrive as JSON ``{"name", "data_b64"}`` and are analyzed in memory.
Demo samples are addressed by id from a fixed manifest; the client never sends
a filesystem path.
"""

import base64
import binascii
import json
import os
import re
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple
from urllib.parse import parse_qs, urlsplit

from zip_fingerprint.web import analysis

HOST = "127.0.0.1"
DEFAULT_PORT = 8765
DEFAULT_MAX_BYTES = 50 * 1024 * 1024
STATIC_DIR = Path(__file__).resolve().parent / "static"
STATIC_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
}
SAMPLE_ID = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")

# Development samples only (gitignored under data/). Never list held-out test sets
# that are still waiting for their one pre-registered evaluation run.
_DATA = Path(os.environ.get("ZIPFP_DATA_DIR", Path(__file__).resolve().parents[3] / "data"))
DEFAULT_SAMPLES: List[Dict[str, str]] = [
    {
        "id": "7zip",
        "title": "7-Zip 26.04 (Windows 11)",
        "kind": "zip",
        "path": str(_DATA / "ground_truth/run-49gonnjf/7zip-root/sample.zip"),
    },
    {
        "id": "winrar",
        "title": "WinRAR 6.23 (Windows 11)",
        "kind": "zip",
        "path": str(_DATA / "ground_truth/run-49gonnjf/winrar-root/sample.zip"),
    },
    {
        "id": "powershell",
        "title": "PowerShell Compress-Archive (Windows 11)",
        "kind": "zip",
        "path": str(_DATA / "ground_truth/run-49gonnjf/powershell-root/sample.zip"),
    },
    {
        "id": "case2-before",
        "title": "Case 2 · trước: 7-Zip 26.04",
        "kind": "case2-before",
        "path": str(_DATA / "modified_samples/run-sw2-gtjtd6ue/S6/before.zip"),
    },
    {
        "id": "case2-after",
        "title": "Case 2 · sau: Bandizip 7.47 xóa target.txt",
        "kind": "case2-after",
        "path": str(_DATA / "modified_samples/run-sw2-gtjtd6ue/S6/after.zip"),
    },
]


class RequestError(Exception):
    def __init__(self, status: HTTPStatus, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.message = message


def _decode_upload(obj: Any, max_bytes: int) -> Tuple[str, bytes]:
    if not isinstance(obj, dict) or not isinstance(obj.get("data_b64"), str):
        raise RequestError(HTTPStatus.BAD_REQUEST, "Thiếu trường data_b64.")
    raw_name = obj.get("name")
    name: str = raw_name if isinstance(raw_name, str) else "upload.zip"
    try:
        data = base64.b64decode(obj["data_b64"], validate=True)
    except (binascii.Error, ValueError):
        raise RequestError(HTTPStatus.BAD_REQUEST, "data_b64 không phải base64 hợp lệ.")
    if len(data) > max_bytes:
        raise RequestError(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, "Tệp vượt giới hạn kích thước.")
    return Path(name).name[:255] or "upload.zip", data


class DemoHandler(BaseHTTPRequestHandler):
    server: "DemoServer"
    server_version = "zip-fingerprint-demo"

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002 - stdlib name
        if os.environ.get("ZIPFP_WEB_LOG"):
            super().log_message(format, *args)

    # ------------------------------------------------------------------ helpers
    def _send(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status: int, payload: Any) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self._send(status, body, "application/json; charset=utf-8")

    def _error(self, status: int, message: str) -> None:
        self._json(status, {"error": message})

    def _read_json(self) -> Any:
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            raise RequestError(HTTPStatus.BAD_REQUEST, "Content-Length không hợp lệ.")
        # base64 grows data by 4/3; allow two files plus JSON overhead.
        limit = self.server.max_bytes * 3 + 4096
        if length < 0:
            raise RequestError(HTTPStatus.BAD_REQUEST, "Content-Length không hợp lệ.")
        if length > limit:
            raise RequestError(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, "Yêu cầu quá lớn.")
        raw = self.rfile.read(length)
        try:
            return json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise RequestError(HTTPStatus.BAD_REQUEST, "Body phải là JSON.")

    # ------------------------------------------------------------------ routes
    def do_GET(self) -> None:  # noqa: N802 - stdlib name
        parts = urlsplit(self.path)
        path = parts.path
        try:
            if path in ("/", "/index.html"):
                return self._static("index.html")
            if path.startswith("/static/"):
                return self._static(path[len("/static/"):])
            if path == "/api/samples":
                return self._json(200, {"samples": self.server.public_samples()})
            if path.startswith("/api/samples/"):
                return self._sample(path[len("/api/samples/"):])
            if path == "/api/bmac":
                q = parse_qs(parts.query)
                extra = q.get("extra", [None])[0] or None
                try:
                    result = analysis.bmac_lookup(
                        q.get("pattern", [""])[0], q.get("entry_type", ["file"])[0], extra
                    )
                except ValueError as exc:
                    raise RequestError(HTTPStatus.BAD_REQUEST, str(exc))
                return self._json(200, result)
            self._error(404, "Không tìm thấy.")
        except RequestError as exc:
            self._error(exc.status, exc.message)

    def do_POST(self) -> None:  # noqa: N802 - stdlib name
        path = urlsplit(self.path).path
        limit = self.server.max_bytes
        try:
            if path not in ("/api/analyze", "/api/compare", "/api/ooxml"):
                return self._error(404, "Không tìm thấy.")
            body = self._read_json()
            if path == "/api/analyze":
                name, data = _decode_upload(body, limit)
                result = analysis.analyze_bytes(name, data)
            elif path == "/api/ooxml":
                name, data = _decode_upload(body, limit)
                result = analysis.ooxml_bytes(name, data)
            else:
                if not isinstance(body, dict):
                    raise RequestError(HTTPStatus.BAD_REQUEST, "Cần before và after.")
                before = _decode_upload(body.get("before"), limit)
                after = _decode_upload(body.get("after"), limit)
                result = analysis.compare_bytes(before, after)
            self._json(200, result)
        except RequestError as exc:
            self._error(exc.status, exc.message)
        except analysis.AnalysisError as exc:
            self._error(400, str(exc))
        except Exception as exc:  # last resort: the page must get JSON, not a dropped socket
            self.log_error("analysis failed: %r", exc)
            self._error(500, f"Lỗi khi phân tích tệp ({type(exc).__name__}).")

    def _static(self, rel: str) -> None:
        if not re.fullmatch(r"[A-Za-z0-9_-]+\.[a-z]+", rel):
            return self._error(404, "Không tìm thấy.")
        target = STATIC_DIR / rel
        if not target.is_file() or target.suffix not in STATIC_TYPES:
            return self._error(404, "Không tìm thấy.")
        self._send(200, target.read_bytes(), STATIC_TYPES[target.suffix])

    def _sample(self, sample_id: str) -> None:
        sample = self.server.sample(sample_id)
        if sample is None:
            return self._error(404, "Không có mẫu này.")
        data = Path(sample["path"]).read_bytes()
        self._send(200, data, "application/zip")


class DemoServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, port: int, samples: Sequence[Dict[str, str]], max_bytes: int) -> None:
        super().__init__((HOST, port), DemoHandler)
        self.max_bytes = max_bytes
        self._samples = [dict(s) for s in samples if SAMPLE_ID.match(s["id"])]

    def _available(self) -> List[Dict[str, str]]:
        return [s for s in self._samples if Path(s["path"]).is_file()]

    def public_samples(self) -> List[Dict[str, str]]:
        return [{k: s[k] for k in ("id", "title", "kind")} for s in self._available()]

    def sample(self, sample_id: str) -> Optional[Dict[str, str]]:
        if not SAMPLE_ID.match(sample_id):
            return None
        return next((s for s in self._available() if s["id"] == sample_id), None)


def make_server(
    port: int = DEFAULT_PORT,
    samples: Optional[Sequence[Dict[str, str]]] = None,
    max_bytes: int = DEFAULT_MAX_BYTES,
) -> DemoServer:
    """Create (but do not start) the demo server bound to 127.0.0.1."""
    return DemoServer(port, DEFAULT_SAMPLES if samples is None else samples, max_bytes)


def serve(port: int = DEFAULT_PORT) -> int:
    srv = make_server(port)
    host, bound = srv.server_address[:2]
    host_text = host.decode() if isinstance(host, bytes) else str(host)
    print(f"zip-fingerprint demo: http://{host_text}:{bound}  (Ctrl+C to stop)", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
    return 0
