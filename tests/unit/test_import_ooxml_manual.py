"""Unit tests for manual OOXML sample importer (PH8-OOXML-001c, #48)."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import zipfile

import pytest

ROOT = Path(__file__).resolve().parents[2]
IMPORT_SCRIPT = ROOT / "scripts" / "import_ooxml_manual.py"
SCHEMA_SCRIPT = ROOT / "scripts" / "ooxml_corpus_schema.py"

_imp_spec = importlib.util.spec_from_file_location("import_ooxml_manual", IMPORT_SCRIPT)
assert _imp_spec is not None and _imp_spec.loader is not None
imp_mod = importlib.util.module_from_spec(_imp_spec)
_imp_spec.loader.exec_module(imp_mod)

_schema_spec = importlib.util.spec_from_file_location("ooxml_corpus_schema", SCHEMA_SCRIPT)
assert _schema_spec is not None and _schema_spec.loader is not None
schema_mod = importlib.util.module_from_spec(_schema_spec)
_schema_spec.loader.exec_module(schema_mod)


def _write_docx(path: Path, creator: str = "Nhom10") -> Path:
    core = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        "<cp:coreProperties "
        'xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
        'xmlns:dc="http://purl.org/dc/elements/1.1/">'
        f"<dc:creator>{creator}</dc:creator>"
        f"<cp:lastModifiedBy>{creator}</cp:lastModifiedBy>"
        "</cp:coreProperties>"
    ).encode("utf-8")
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("[Content_Types].xml", b"<Types/>")
        zf.writestr("word/document.xml", b"<doc>manual</doc>")
        zf.writestr("docProps/core.xml", core)
    return path


def test_import_clean_manual_sample_updates_catalogue(tmp_path: Path) -> None:
    archive = _write_docx(tmp_path / "gdocs.docx", creator="Nhom10")
    shot = tmp_path / "version.png"
    shot.write_bytes(b"\x89PNG\r\n\x1a\nfake")

    data_dir = tmp_path / "data"
    record = imp_mod.import_manual_sample(
        data_dir=data_dir,
        software_name="Google Docs",
        software_version="web-2026-12",
        os_name="Cloud",
        os_version="Google Workspace",
        document_type="docx",
        archive_path=archive,
        steps=["Enter neutral document.txt", "Download as .docx"],
        recorded_at="2026-12-01T06:00:00Z",
        screenshot_path=shot,
        forbidden_terms=("MyGoogleAccount",),
    )
    assert record["creation_mode"] == "manual"
    assert record["docprops_clean"] is True
    assert "version_screenshot_sha256" in record

    catalogue = json.loads((data_dir / "ooxml_metadata.json").read_text(encoding="utf-8"))
    assert schema_mod.validate_catalogue(catalogue, root=ROOT) == []


def test_import_rejects_leaked_google_or_wps_account(tmp_path: Path) -> None:
    dirty = _write_docx(tmp_path / "wps_dirty.docx", creator="MyWPSAccount")
    with pytest.raises(ValueError, match="docProps sanitization failed"):
        imp_mod.import_manual_sample(
            data_dir=tmp_path / "data",
            software_name="WPS Writer",
            software_version="12.2.0",
            os_name="Windows",
            os_version="10.0.26200",
            document_type="docx",
            archive_path=dirty,
            steps=["Save as .docx"],
            forbidden_terms=("MyWPSAccount",),
        )


def test_cli_import_manual_sample(tmp_path: Path) -> None:
    clean = _write_docx(tmp_path / "wps_clean.docx", creator="Nhom10")
    data_dir = tmp_path / "data"
    proc = subprocess.run(
        [
            sys.executable,
            str(IMPORT_SCRIPT),
            "--data-dir",
            str(data_dir),
            "--software",
            "WPS Writer",
            "--version",
            "12.2.0",
            "--os-name",
            "Windows",
            "--os-version",
            "10.0.26200",
            "--doc-type",
            "docx",
            "--archive",
            str(clean),
            "--step",
            "Set User Info = Nhom10",
            "--step",
            "Save as .docx",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0
    assert (data_dir / "ooxml_metadata.json").is_file()
