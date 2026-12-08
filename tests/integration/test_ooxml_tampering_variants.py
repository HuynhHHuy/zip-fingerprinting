"""Tests for experiments/ooxml_tampering_variants.py (#72 test-set variants)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import zipfile

import pytest

from experiments import ooxml_tampering_variants as tv

_WORD_APP = (
    b'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\r\n'
    b'<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/'
    b'extended-properties"><Template>Normal.dotm</Template><Words>22</Words>'
    b"<Application>Microsoft Office Word</Application><AppVersion>16.0000</AppVersion>"
    b"</Properties>"
)
_TEMPLATE_APP = (
    Path(__file__).resolve().parents[1] / "fixtures" / "ooxml" / "python_docx_default_app.xml"
)


def _word_like(path: Path, marker: str = "#11") -> Path:
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for name, data in (
            ("[Content_Types].xml", b"<Types/>"),
            ("_rels/.rels", b"<Relationships/>"),
            ("word/document.xml", f"<w:t>Bao cao OOXML {marker}</w:t>".encode()),
            ("docProps/app.xml", _WORD_APP),
        ):
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            zf.writestr(info, data)
    return path


def _members(path: Path) -> dict[str, bytes]:
    with zipfile.ZipFile(path) as zf:
        return {i.filename: zf.read(i.filename) for i in zf.infolist()}


def test_rezip_with_document_edit_changes_only_document_xml(tmp_path: Path) -> None:
    src = _word_like(tmp_path / "src.docx")
    dst = tmp_path / "va.docx"
    tv.rezip_with_document_edit(src, dst)
    before, after = _members(src), _members(dst)
    assert list(after) == list(before)
    assert after["word/document.xml"] != before["word/document.xml"]
    assert tv.EDIT_MARKER.encode() in after["word/document.xml"]
    for name in ("[Content_Types].xml", "_rels/.rels", "docProps/app.xml"):
        assert after[name] == before[name]
    with zipfile.ZipFile(dst) as zf:
        assert all(i.date_time[0] != 1980 for i in zf.infolist())
        assert all(i.compress_type == zipfile.ZIP_DEFLATED for i in zf.infolist())


def test_rezip_with_document_edit_requires_document_xml(tmp_path: Path) -> None:
    src = tmp_path / "x.docx"
    with zipfile.ZipFile(src, "w") as zf:
        zf.writestr("[Content_Types].xml", b"<Types/>")
    with pytest.raises(ValueError, match="word/document.xml"):
        tv.rezip_with_document_edit(src, tmp_path / "out.docx")


def test_spoof_application_replaces_only_application_value() -> None:
    out = tv.spoof_application(_WORD_APP, "LibreOffice/24.8.3")
    assert b"<Application>LibreOffice/24.8.3</Application>" in out
    assert b"Microsoft Office Word" not in out
    assert out.replace(b"LibreOffice/24.8.3", b"Microsoft Office Word") == _WORD_APP


def test_spoof_application_requires_application_element() -> None:
    with pytest.raises(ValueError, match="Application"):
        tv.spoof_application(b"<Properties/>", "LibreOffice/24.8.3")


def test_rezip_with_app_xml_replaces_app_xml(tmp_path: Path) -> None:
    src = _word_like(tmp_path / "src.docx")
    dst = tmp_path / "ve.docx"
    template = _TEMPLATE_APP.read_bytes()
    tv.rezip_with_document_edit(src, dst, app_xml=template)
    after = _members(dst)
    assert after["docProps/app.xml"] == template
    assert tv.EDIT_MARKER.encode() in after["word/document.xml"]


def test_build_variants_writes_four_kinds_and_manifest(tmp_path: Path) -> None:
    source_dir = tmp_path / "t2"
    source_dir.mkdir()
    _word_like(source_dir / "ms_word_11.docx", "#11")
    _word_like(source_dir / "ms_word_12.docx", "#12")
    out = tmp_path / "variants"

    calls: list[tuple[Path, Path]] = []

    def fake_python_docx_edit(src: Path, dst: Path) -> None:
        calls.append((src, dst))
        dst.write_bytes(src.read_bytes())

    manifest = tv.build_variants(
        [source_dir / "ms_word_11.docx", source_dir / "ms_word_12.docx"],
        out,
        template_app_xml=_TEMPLATE_APP,
        python_docx_edit=fake_python_docx_edit,
    )
    for kind in tv.KINDS:
        assert sorted(p.name for p in (out / kind).iterdir()) == [
            f"{kind}_ms_word_11.docx",
            f"{kind}_ms_word_12.docx",
        ]
    assert len(calls) == 2
    stored = json.loads((out / "variants.json").read_text(encoding="utf-8"))
    assert stored == manifest
    assert (
        stored["template_app_xml_sha256"] == hashlib.sha256(_TEMPLATE_APP.read_bytes()).hexdigest()
    )
    assert len(stored["variants"]) == 8
    first = stored["variants"][0]
    assert set(first) == {"kind", "source", "source_sha256", "path", "sha256", "recipe"}
    for row in stored["variants"]:
        assert hashlib.sha256((out / row["path"]).read_bytes()).hexdigest() == row["sha256"]
    vc = _members(out / "vc" / "vc_ms_word_11.docx")
    assert b"<Application>LibreOffice/24.8.3</Application>" in vc["docProps/app.xml"]


def test_build_variants_refuses_non_empty_output(tmp_path: Path) -> None:
    src = _word_like(tmp_path / "ms_word_11.docx")
    out = tmp_path / "variants"
    out.mkdir()
    (out / "old.txt").write_text("x", encoding="utf-8")
    with pytest.raises(ValueError, match="not empty"):
        tv.build_variants([src], out, template_app_xml=_TEMPLATE_APP)


def test_python_docx_edit_adds_paragraph_and_keeps_app_xml(tmp_path: Path) -> None:
    docx = pytest.importorskip("docx")
    src = tmp_path / "src.docx"
    doc = docx.Document()
    doc.add_paragraph("Bao cao OOXML #11")
    doc.save(str(src))
    dst = tmp_path / "vp.docx"
    tv.python_docx_edit(src, dst)
    assert tv.EDIT_MARKER in [p.text for p in docx.Document(str(dst)).paragraphs]
    assert _members(dst)["docProps/app.xml"] == _members(src)["docProps/app.xml"]
