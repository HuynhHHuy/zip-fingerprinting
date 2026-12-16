"""Integration tests for the local web demo server (real HTTP on 127.0.0.1)."""

import base64
import io
import json
import threading
import urllib.error
import urllib.request
import zipfile

import pytest

from zip_fingerprint.web import server as web_server


def make_zip(files):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for name, data in files.items():
            zf.writestr(name, data)
    return buf.getvalue()


@pytest.fixture()
def running(tmp_path):
    sample = tmp_path / "s.zip"
    sample.write_bytes(make_zip({"a.txt": b"hi"}))
    samples = [
        {"id": "demo-a", "title": "Mẫu A", "kind": "zip", "path": str(sample)},
        {"id": "missing", "title": "Thiếu", "kind": "zip", "path": str(tmp_path / "nope.zip")},
    ]
    srv = web_server.make_server(port=0, samples=samples, max_bytes=4096)
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    yield srv
    srv.shutdown()
    srv.server_close()


def url(srv, path):
    host, port = srv.server_address[:2]
    return f"http://{host}:{port}{path}"


def request(srv, path, body=None, method=None):
    data = None
    if body is not None:
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
    req = urllib.request.Request(url(srv, path), data=data, method=method)
    if data is not None:
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status, resp.headers, resp.read()
    except urllib.error.HTTPError as err:
        return err.code, err.headers, err.read()


def b64(data):
    return base64.b64encode(data).decode()


def test_binds_loopback_only(running):
    assert running.server_address[0] == "127.0.0.1"


def test_index_page_is_served(running):
    status, headers, body = request(running, "/")
    assert status == 200
    assert headers["Content-Type"].startswith("text/html")
    assert b"zip-fingerprint" in body


def test_static_path_traversal_is_refused(running):
    status, _, _ = request(running, "/static/../server.py")
    assert status == 404


def test_analyze_returns_structure_and_classification(running):
    status, _, body = request(
        running, "/api/analyze", {"name": "a.zip", "data_b64": b64(make_zip({"a.txt": b"x"}))}
    )
    assert status == 200
    payload = json.loads(body)
    assert payload["structure"]["entries"][0]["name"] == "a.txt"
    assert set(payload["classification"]) == {"paper", "observed"}


def test_analyze_rejects_bad_base64(running):
    status, _, body = request(running, "/api/analyze", {"name": "a.zip", "data_b64": "@@@"})
    assert status == 400
    assert "error" in json.loads(body)


def test_analyze_rejects_non_zip(running):
    status, _, body = request(running, "/api/analyze", {"name": "a.zip", "data_b64": b64(b"junk")})
    assert status == 400
    assert "error" in json.loads(body)


def test_oversized_body_is_refused(running):
    big = {"name": "a.zip", "data_b64": b64(b"\0" * 8192)}
    status, _, _ = request(running, "/api/analyze", big)
    assert status == 413


def test_compare_endpoint(running):
    before = make_zip({"keep.txt": b"k", "target.txt": b"t"})
    after = make_zip({"keep.txt": b"k"})
    status, _, body = request(
        running,
        "/api/compare",
        {
            "before": {"name": "b.zip", "data_b64": b64(before)},
            "after": {"name": "a.zip", "data_b64": b64(after)},
        },
    )
    assert status == 200
    assert json.loads(body)["baseline"]["removed"] == ["target.txt"]


def test_ooxml_endpoint(running):
    status, _, body = request(
        running, "/api/ooxml", {"name": "p.zip", "data_b64": b64(make_zip({"a.txt": b"x"}))}
    )
    assert status == 200
    assert json.loads(body)["is_opc_package"] is False


def test_bmac_endpoint(running):
    status, _, body = request(running, "/api/bmac?pattern=EEER&entry_type=file&extra=0x000A")
    assert status == 200
    assert json.loads(body)["candidates"]
    status, _, _ = request(running, "/api/bmac?pattern=ZZZZ&entry_type=file")
    assert status == 400


def test_samples_list_hides_missing_and_never_exposes_paths(running):
    status, _, body = request(running, "/api/samples")
    assert status == 200
    listed = json.loads(body)["samples"]
    assert [s["id"] for s in listed] == ["demo-a"]
    assert all("path" not in s for s in listed)


def test_sample_download_and_unknown_id(running):
    status, headers, body = request(running, "/api/samples/demo-a")
    assert status == 200
    assert body[:2] == b"PK"
    assert headers["Content-Type"] == "application/zip"
    assert request(running, "/api/samples/missing")[0] == 404
    assert request(running, "/api/samples/..%2Fsecret")[0] == 404


def test_unexpected_analysis_error_returns_json_500(running):
    """compare_archives raises ValueError on duplicate names; the client must still get JSON."""
    import warnings

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")  # zipfile warns about the duplicate name
        dup = make_zip({"a.txt": b"1"})
        buf = io.BytesIO(dup)
        with zipfile.ZipFile(buf, "a") as zf:
            zf.writestr("a.txt", b"2")
    body = {"before": {"name": "b.zip", "data_b64": b64(dup)},
            "after": {"name": "a.zip", "data_b64": b64(buf.getvalue())}}
    status, headers, raw = request(running, "/api/compare", body)
    assert status == 500
    assert headers["Content-Type"].startswith("application/json")
    assert json.loads(raw)["error"]


def test_negative_content_length_is_refused_without_hanging(running):
    import socket

    host, port = running.server_address[:2]
    with socket.create_connection((host, port), timeout=5) as sock:
        sock.sendall(b"POST /api/analyze HTTP/1.1\r\nHost: x\r\nContent-Length: -1\r\n\r\n")
        reply = sock.recv(4096)
    assert reply.split(b" ")[1] == b"400"


def test_unknown_api_route_is_404(running):
    assert request(running, "/api/nope")[0] == 404


def test_serve_banner_survives_legacy_console_encoding(monkeypatch):
    """A cp1252 console (default Windows) must not crash the startup banner."""
    buf = io.BytesIO()
    monkeypatch.setattr("sys.stdout", io.TextIOWrapper(buf, encoding="cp1252"))

    class Stub:
        server_address = ("127.0.0.1", 8765)

        def serve_forever(self):
            raise KeyboardInterrupt

        def server_close(self):
            pass

    monkeypatch.setattr(web_server, "make_server", lambda port: Stub())
    assert web_server.serve(8765) == 0
    assert b"http://127.0.0.1:8765" in buf.getvalue()
