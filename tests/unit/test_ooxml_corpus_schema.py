"""Unit tests for OOXML corpus neutral sources, schema v1, and docProps sanitization (#46)."""

from __future__ import annotations

import base64
import copy
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import unicodedata
import xml.etree.ElementTree as ET
import zipfile

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "ooxml_corpus_schema.py"
METADATA = ROOT / "data" / "ooxml_metadata.json"
SOURCES_DIR = ROOT / "data" / "ooxml_corpus" / "sources"
CORPUS_JPG = ROOT / "scripts" / "fixtures" / "corpus.jpg"

_spec = importlib.util.spec_from_file_location("ooxml_corpus_schema", SCRIPT)
assert _spec is not None and _spec.loader is not None
schema_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(schema_mod)


def _valid_automated_sample() -> dict[str, object]:
    return {
        "id": "lo-writer-docx-01",
        "software": {"name": "LibreOffice Writer", "version": "24.8.3"},
        "os": {"name": "Windows", "version": "10.0.26200"},
        "document_type": "docx",
        "creation_mode": "automated",
        "argv": ["soffice", "--headless", "--convert-to", "docx", "document.fodt"],
        "label": "LibreOffice Writer",
        "label_basis": "CLI invocation of soffice --headless --convert-to docx",
        "status": "generated",
        "path": "run-001/lo_writer.docx",
        "sha256": "a" * 64,
        "size": 12345,
        "docprops_clean": True,
    }


def _valid_manual_sample() -> dict[str, object]:
    return {
        "id": "gdocs-docx-01",
        "software": {"name": "Google Docs", "version": "web-2026-11"},
        "os": {"name": "Cloud", "version": "Google Workspace"},
        "document_type": "docx",
        "creation_mode": "manual",
        "steps": [
            "Open neutral document in Google Docs",
            "Download as Microsoft Word (.docx)",
        ],
        "recorded_at": "2026-11-30T10:00:00Z",
        "label": "Google Docs",
        "label_basis": "Manual export checklist and version screenshot",
        "status": "generated",
        "path": "run-001/gdocs.docx",
        "sha256": "b" * 64,
        "size": 9876,
        "docprops_clean": True,
    }


def _write_ooxml_zip(
    path: Path,
    *,
    core_xml: bytes | None = None,
    app_xml: bytes | None = None,
    custom_xml: bytes | None = None,
) -> Path:
    default_core = (
        b'<?xml version="1.0" encoding="UTF-8"?>'
        b"<cp:coreProperties "
        b'xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
        b'xmlns:dc="http://purl.org/dc/elements/1.1/">'
        b"<dc:creator>Nhom10</dc:creator>"
        b"<cp:lastModifiedBy>Nhom10</cp:lastModifiedBy>"
        b"</cp:coreProperties>"
    )
    default_app = (
        b'<?xml version="1.0" encoding="UTF-8"?>'
        b"<Properties "
        b'xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties">'
        b"<Application>LibreOffice</Application>"
        b"<Company>Nhom10</Company>"
        b"</Properties>"
    )
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("[Content_Types].xml", b"<Types/>")
        zf.writestr("docProps/core.xml", core_xml if core_xml is not None else default_core)
        zf.writestr("docProps/app.xml", app_xml if app_xml is not None else default_app)
        if custom_xml is not None:
            zf.writestr("docProps/custom.xml", custom_xml)
    return path


def test_committed_ooxml_metadata_and_sources_are_valid() -> None:
    data = json.loads(METADATA.read_text(encoding="utf-8"))
    errors = schema_mod.validate_catalogue(data, root=ROOT)
    assert errors == []
    assert data["neutral_author"] == "Nhom10"
    assert len(data["sources"]) == 5


def test_neutral_document_fodt_contains_vietnamese_table_author_and_corpus_image() -> None:
    fodt_path = SOURCES_DIR / "document.fodt"
    raw_text = fodt_path.read_text(encoding="utf-8")
    assert raw_text == unicodedata.normalize("NFC", raw_text)
    root = ET.fromstring(raw_text)

    ns = {
        "office": "urn:oasis:names:tc:opendocument:xmlns:office:1.0",
        "meta": "urn:oasis:names:tc:opendocument:xmlns:meta:1.0",
        "dc": "http://purl.org/dc/elements/1.1/",
        "table": "urn:oasis:names:tc:opendocument:xmlns:table:1.0",
    }
    initial_creator = root.find(".//meta:initial-creator", ns)
    dc_creator = root.find(".//dc:creator", ns)
    assert initial_creator is not None and initial_creator.text == "Nhom10"
    assert dc_creator is not None and dc_creator.text == "Nhom10"

    rows = root.findall(".//table:table/table:table-row", ns)
    assert len(rows) == 3

    binary_node = root.find(".//office:binary-data", ns)
    assert binary_node is not None and binary_node.text
    embedded_bytes = base64.b64decode(binary_node.text.strip())
    assert embedded_bytes == CORPUS_JPG.read_bytes()
    assert "tiếng Việt" in raw_text


def test_neutral_workbook_fods_contains_two_sheets_formulas_and_author() -> None:
    fods_path = SOURCES_DIR / "workbook.fods"
    raw_text = fods_path.read_text(encoding="utf-8")
    assert raw_text == unicodedata.normalize("NFC", raw_text)
    root = ET.fromstring(raw_text)

    ns = {
        "meta": "urn:oasis:names:tc:opendocument:xmlns:meta:1.0",
        "dc": "http://purl.org/dc/elements/1.1/",
        "table": "urn:oasis:names:tc:opendocument:xmlns:table:1.0",
    }
    initial_creator = root.find(".//meta:initial-creator", ns)
    dc_creator = root.find(".//dc:creator", ns)
    assert initial_creator is not None and initial_creator.text == "Nhom10"
    assert dc_creator is not None and dc_creator.text == "Nhom10"

    tables = root.findall(".//table:table", ns)
    table_names = [t.attrib[f"{{{ns['table']}}}name"] for t in tables]
    assert table_names == ["TongHop", "ChiTiet"]

    formula_attr = f"{{{ns['table']}}}formula"
    formulas = [
        cell.attrib[formula_attr]
        for cell in root.findall(".//table:table-cell", ns)
        if formula_attr in cell.attrib
    ]
    assert any("SUM" in f for f in formulas)
    assert any("AVERAGE" in f for f in formulas)
    assert any("ChiTiet" in f for f in formulas)


def test_validate_catalogue_accepts_automated_manual_and_skipped() -> None:
    base = json.loads(METADATA.read_text(encoding="utf-8"))
    base["samples"] = [
        _valid_automated_sample(),
        _valid_manual_sample(),
        {
            "id": "ms-word-docx-01",
            "software": {"name": "Microsoft Word", "version": "16"},
            "os": {"name": "Ubuntu", "version": "26.04"},
            "document_type": "docx",
            "creation_mode": "automated",
            "argv": ["winword.exe"],
            "label": "Microsoft Word",
            "label_basis": "COM automation matrix cell",
            "status": "skipped",
            "reason": "Microsoft Word is not available on Ubuntu",
        },
    ]
    assert schema_mod.validate_catalogue(base) == []


@pytest.mark.parametrize(
    ("mutator", "expected_fragment"),
    [
        (lambda d: d.__setitem__("schema", "ooxml-corpus/v0"), "schema"),
        (
            lambda d: d["samples"].extend([_valid_automated_sample(), _valid_automated_sample()]),
            "duplicated",
        ),
        (
            lambda d: d["samples"].append({**_valid_automated_sample(), "sha256": "XYZ"}),
            "sha256",
        ),
        (
            lambda d: d["samples"].append({**_valid_automated_sample(), "argv": []}),
            "argv",
        ),
        (
            lambda d: d["samples"].append({**_valid_manual_sample(), "steps": []}),
            "steps",
        ),
        (
            lambda d: d["samples"].append({**_valid_automated_sample(), "docprops_clean": False}),
            "docprops_clean",
        ),
        (
            lambda d: d["samples"].append({**_valid_automated_sample(), "label_basis": ""}),
            "label_basis",
        ),
        (
            lambda d: d["samples"].append({**_valid_automated_sample(), "path": "../escape.docx"}),
            "path",
        ),
    ],
)
def test_validate_catalogue_rejects_invalid_entries(
    mutator: object, expected_fragment: str
) -> None:
    base = copy.deepcopy(json.loads(METADATA.read_text(encoding="utf-8")))
    mutator(base)  # type: ignore[operator]
    errors = schema_mod.validate_catalogue(base)
    assert errors
    assert any(expected_fragment in err for err in errors)


def test_check_ooxml_docprops_passes_on_clean_archive(tmp_path: Path) -> None:
    archive = _write_ooxml_zip(tmp_path / "clean.docx")
    assert schema_mod.check_ooxml_docprops(archive) == []


def test_check_ooxml_docprops_flags_personal_metadata_and_forbidden_terms(
    tmp_path: Path,
) -> None:
    core = (
        b'<?xml version="1.0" encoding="UTF-8"?>'
        b"<cp:coreProperties "
        b'xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
        b'xmlns:dc="http://purl.org/dc/elements/1.1/">'
        b"<dc:creator>Nguyen Van A</dc:creator>"
        b"<cp:lastModifiedBy>alice@example.com</cp:lastModifiedBy>"
        b"<dc:description>C:\\Users\\Alice\\Desktop\\secret.docx</dc:description>"
        b"</cp:coreProperties>"
    )
    app = (
        b'<?xml version="1.0" encoding="UTF-8"?>'
        b"<Properties "
        b'xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties">'
        b"<Manager>Bob</Manager>"
        b"<Company>Acme Corp</Company>"
        b"</Properties>"
    )
    custom = (
        b'<?xml version="1.0" encoding="UTF-8"?>'
        b"<Properties "
        b'xmlns="http://schemas.openxmlformats.org/officeDocument/2006/custom-properties">'
        b'<property name="Source">/home/bob/notes.txt</property>'
        b"</Properties>"
    )
    archive = _write_ooxml_zip(
        tmp_path / "dirty.docx", core_xml=core, app_xml=app, custom_xml=custom
    )
    violations = schema_mod.check_ooxml_docprops(archive, forbidden_terms=("SecretHost",))
    joined = "\n".join(violations)
    assert "Nguyen Van A" in joined
    assert "email" in joined
    assert "personal filesystem path" in joined
    assert "Bob" in joined
    assert "Acme Corp" in joined

    custom_forbid = (
        b'<?xml version="1.0" encoding="UTF-8"?>'
        b"<Properties><property>Built on SecretHost</property></Properties>"
    )
    archive2 = _write_ooxml_zip(tmp_path / "forbid.docx", custom_xml=custom_forbid)
    v2 = schema_mod.check_ooxml_docprops(archive2, forbidden_terms=("secrethost",))
    assert any("forbidden term" in item for item in v2)


def test_check_ooxml_docprops_rejects_doctype_and_oversized_xml(
    tmp_path: Path,
) -> None:
    dtd_xml = b'<?xml version="1.0"?><!DOCTYPE foo [<!ENTITY xxe "bad">]><root/>'
    dtd_zip = _write_ooxml_zip(tmp_path / "dtd.docx", core_xml=dtd_xml)
    v_dtd = schema_mod.check_ooxml_docprops(dtd_zip)
    assert any("DTD/ENTITY" in item for item in v_dtd)

    huge_xml = b"<root>" + (b"a" * (schema_mod.MAX_XML_BYTES + 10)) + b"</root>"
    huge_zip = _write_ooxml_zip(tmp_path / "huge.docx", app_xml=huge_xml)
    v_huge = schema_mod.check_ooxml_docprops(huge_zip)
    assert any("exceeds" in item for item in v_huge)


def test_cli_validate_and_check_docprops(tmp_path: Path) -> None:
    ok_val = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "validate",
            str(METADATA),
            "--root",
            str(ROOT),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert ok_val.returncode == 0

    bad_json = tmp_path / "bad.json"
    bad_json.write_text('{"schema": "wrong"}', encoding="utf-8")
    fail_val = subprocess.run(
        [sys.executable, str(SCRIPT), "validate", str(bad_json)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert fail_val.returncode == 1

    clean_zip = _write_ooxml_zip(tmp_path / "clean.docx")
    ok_doc = subprocess.run(
        [sys.executable, str(SCRIPT), "check-docprops", str(clean_zip)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert ok_doc.returncode == 0

    dirty_core = b"<core><creator>RealUser</creator></core>"
    dirty_zip = _write_ooxml_zip(tmp_path / "dirty.docx", core_xml=dirty_core)
    fail_doc = subprocess.run(
        [sys.executable, str(SCRIPT), "check-docprops", str(dirty_zip)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert fail_doc.returncode == 1
