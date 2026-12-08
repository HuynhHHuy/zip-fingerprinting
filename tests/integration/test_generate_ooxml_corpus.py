"""Integration tests for automated OOXML corpus generator (PH8-OOXML-001b, #47)."""

from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[2]
GEN_SCRIPT = ROOT / "scripts" / "generate_ooxml_corpus.py"
SCHEMA_SCRIPT = ROOT / "scripts" / "ooxml_corpus_schema.py"

_gen_spec = importlib.util.spec_from_file_location("generate_ooxml_corpus", GEN_SCRIPT)
assert _gen_spec is not None and _gen_spec.loader is not None
gen_mod = importlib.util.module_from_spec(_gen_spec)
_gen_spec.loader.exec_module(gen_mod)

_schema_spec = importlib.util.spec_from_file_location("ooxml_corpus_schema", SCHEMA_SCRIPT)
assert _schema_spec is not None and _schema_spec.loader is not None
schema_mod = importlib.util.module_from_spec(_schema_spec)
_schema_spec.loader.exec_module(schema_mod)


def _write_synthetic_docx(path: Path, creator: str = "Nhom10", extra_text: str = "") -> None:
    core = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        "<cp:coreProperties "
        'xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
        'xmlns:dc="http://purl.org/dc/elements/1.1/">'
        f"<dc:creator>{creator}</dc:creator>"
        f"<cp:lastModifiedBy>{creator}</cp:lastModifiedBy>"
        "</cp:coreProperties>"
    ).encode("utf-8")
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("[Content_Types].xml", b"<Types/>")
        zf.writestr("word/document.xml", f"<doc>{extra_text}</doc>".encode("utf-8"))
        zf.writestr("docProps/core.xml", core)


def test_missing_tools_are_recorded_as_skipped_with_valid_schema(tmp_path: Path) -> None:
    def missing_dispatcher(
        tool_id: str, idx: int, out_file: Path, soffice_override: str | None
    ) -> dict[str, object]:
        return {
            "status": "skipped",
            "version": "unavailable",
            "argv": [tool_id],
            "reason": f"{tool_id} is not installed.",
        }

    report = gen_mod.generate_ooxml_corpus(
        data_dir=tmp_path,
        tools=("libreoffice_writer", "python_docx"),
        count=2,
        dispatcher=missing_dispatcher,
    )
    assert len(report["samples"]) == 4
    assert all(s["status"] == "skipped" for s in report["samples"])
    assert all("not installed" in s["reason"] for s in report["samples"])

    catalogue = json.loads((tmp_path / "ooxml_metadata.json").read_text(encoding="utf-8"))
    assert schema_mod.validate_catalogue(catalogue, root=ROOT) == []


def test_clean_generated_samples_pass_docprops_and_record_distinct_sha256(
    tmp_path: Path,
) -> None:
    def clean_dispatcher(
        tool_id: str, idx: int, out_file: Path, soffice_override: str | None
    ) -> dict[str, object]:
        _write_synthetic_docx(out_file, creator="Nhom10", extra_text=f"sample-{idx}")
        return {"status": "generated", "version": "1.0.0", "argv": [tool_id, str(idx)]}

    report = gen_mod.generate_ooxml_corpus(
        data_dir=tmp_path,
        tools=("python_docx",),
        count=3,
        dispatcher=clean_dispatcher,
    )
    samples = report["samples"]
    assert len(samples) == 3
    assert all(s["status"] == "generated" and s["docprops_clean"] is True for s in samples)
    hashes = {s["sha256"] for s in samples}
    assert len(hashes) == 3
    for s in samples:
        target = tmp_path / s["path"]
        assert hashlib.sha256(target.read_bytes()).hexdigest() == s["sha256"]

    catalogue = json.loads((tmp_path / "ooxml_metadata.json").read_text(encoding="utf-8"))
    assert schema_mod.validate_catalogue(catalogue, root=ROOT) == []


def test_dirty_docprops_marks_sample_failed(tmp_path: Path) -> None:
    def dirty_dispatcher(
        tool_id: str, idx: int, out_file: Path, soffice_override: str | None
    ) -> dict[str, object]:
        _write_synthetic_docx(out_file, creator="alice@example.com")
        return {"status": "generated", "version": "1.0.0", "argv": [tool_id]}

    report = gen_mod.generate_ooxml_corpus(
        data_dir=tmp_path,
        tools=("python_docx",),
        count=1,
        dispatcher=dirty_dispatcher,
    )
    sample = report["samples"][0]
    assert sample["status"] == "failed"
    assert sample["docprops_clean"] is False
    assert "docProps sanitization failed" in sample["reason"]


def test_cli_runs_and_writes_atomic_metadata(tmp_path: Path) -> None:
    proc = subprocess.run(
        [
            sys.executable,
            str(GEN_SCRIPT),
            "--data-dir",
            str(tmp_path),
            "--tool",
            "libreoffice_writer",
            "--soffice",
            str(tmp_path / "nonexistent-soffice"),
            "--count",
            "1",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 2
    assert (tmp_path / "ooxml_metadata.json").is_file()
    catalogue = json.loads((tmp_path / "ooxml_metadata.json").read_text(encoding="utf-8"))
    assert schema_mod.validate_catalogue(catalogue, root=ROOT) == []


def test_ms_office_com_timeout_returns_failed_result(tmp_path: Path, monkeypatch: object) -> None:
    monkeypatch.setattr(gen_mod.platform, "system", lambda: "Windows")  # type: ignore[attr-defined]

    def fake_timeout(*args: object, **kwargs: object) -> object:
        raise subprocess.TimeoutExpired(cmd=["powershell"], timeout=120)

    monkeypatch.setattr(gen_mod.subprocess, "run", fake_timeout)  # type: ignore[attr-defined]
    res = gen_mod._run_ms_office_com("ms_word", 1, tmp_path / "out.docx")
    assert res["status"] == "failed"
    assert "timed out" in res["reason"]


def test_find_soffice_prefers_console_wrapper_on_windows(
    tmp_path: Path, monkeypatch: object
) -> None:
    program = tmp_path / "LibreOffice" / "program"
    program.mkdir(parents=True)
    exe = program / "soffice.exe"
    com = program / "soffice.com"
    exe.write_bytes(b"")
    com.write_bytes(b"")
    monkeypatch.setattr(gen_mod.platform, "system", lambda: "Windows")  # type: ignore[attr-defined]

    def fake_which(name: str) -> str | None:
        return str(exe) if name == "soffice" else None

    monkeypatch.setattr(gen_mod.shutil, "which", fake_which)  # type: ignore[attr-defined]
    assert gen_mod._find_soffice(None) == str(com)
    assert gen_mod._find_soffice(str(exe)) == str(com)


def test_find_soffice_keeps_exe_when_console_wrapper_missing(
    tmp_path: Path, monkeypatch: object
) -> None:
    exe = tmp_path / "soffice.exe"
    exe.write_bytes(b"")
    monkeypatch.setattr(gen_mod.platform, "system", lambda: "Windows")  # type: ignore[attr-defined]
    assert gen_mod._find_soffice(str(exe)) == str(exe)


def test_libreoffice_timeout_returns_failed_result(tmp_path: Path, monkeypatch: object) -> None:
    fake = tmp_path / "soffice"
    fake.write_bytes(b"")

    def fake_timeout(*args: object, **kwargs: object) -> object:
        raise subprocess.TimeoutExpired(cmd=[str(fake), "--version"], timeout=30)

    monkeypatch.setattr(gen_mod.subprocess, "run", fake_timeout)  # type: ignore[attr-defined]
    res = gen_mod._run_libreoffice("libreoffice_writer", 1, tmp_path / "out.docx", str(fake))
    assert res["status"] == "failed"
    assert "timed out" in res["reason"]


def test_start_index_numbers_samples_from_given_index(tmp_path: Path) -> None:
    seen: list[int] = []

    def recording_dispatcher(
        tool_id: str, idx: int, out_file: Path, soffice_override: str | None
    ) -> dict[str, object]:
        seen.append(idx)
        _write_synthetic_docx(out_file, extra_text=f"sample-{idx}")
        return {"status": "generated", "version": "1.0.0", "argv": [tool_id, str(idx)]}

    report = gen_mod.generate_ooxml_corpus(
        data_dir=tmp_path,
        tools=("python_docx",),
        count=2,
        start_index=6,
        dispatcher=recording_dispatcher,
    )
    assert seen == [6, 7]
    assert [s["id"].rsplit("-", 1)[-1] for s in report["samples"]] == ["06", "07"]
    assert [Path(s["path"]).name for s in report["samples"]] == [
        "python_docx_06.docx",
        "python_docx_07.docx",
    ]
    assert report["start_index"] == 6


def test_cli_rejects_start_index_below_one(tmp_path: Path) -> None:
    proc = subprocess.run(
        [sys.executable, str(GEN_SCRIPT), "--data-dir", str(tmp_path), "--start-index", "0"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 2
    assert "--start-index must be >= 1" in proc.stderr
    assert not (tmp_path / "ooxml_metadata.json").exists()
