"""Integration tests for the #50 OOXML held-out evaluator (experiments/evaluate_ooxml.py)."""

from __future__ import annotations

import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
from typing import Any, Dict, List
import zipfile

import pytest

from experiments import evaluate_ooxml as ev

ROOT = Path(__file__).resolve().parents[2]


class _NonSeekableWriter(io.RawIOBase):
    def __init__(self, handle: Any) -> None:
        self._handle = handle

    def writable(self) -> bool:
        return True

    def seekable(self) -> bool:
        return False

    def write(self, data: Any) -> int:
        return int(self._handle.write(data))


def _python_docx_like(path: Path, marker: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", b"<Types/>")
        zf.writestr("_rels/.rels", b"<Relationships/>")
        zf.writestr("word/document.xml", f"<doc>{marker}</doc>".encode())
        zf.writestr("docProps/core.xml", b"<cp/>")


def _google_like(path: Path, marker: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "wb") as raw:
        with zipfile.ZipFile(_NonSeekableWriter(raw), "w") as zf:
            for name, payload in (
                ("word/document.xml", f"<doc>{marker}</doc>".encode()),
                ("_rels/.rels", b"<Relationships/>"),
                ("[Content_Types].xml", b"<Types/>"),
            ):
                info = zipfile.ZipInfo(name, date_time=(2026, 12, 8, 1, 2, 4))
                info.compress_type = zipfile.ZIP_DEFLATED
                zf.writestr(info, payload)


def _sample(data_dir: Path, rel: str, name: str, status: str = "generated") -> Dict[str, Any]:
    record: Dict[str, Any] = {
        "id": f"s-{Path(rel).stem}",
        "software": {"name": name, "version": "1"},
        "document_type": Path(rel).suffix.lstrip("."),
        "status": status,
    }
    if status == "generated":
        raw = (data_dir / rel).read_bytes()
        record.update(path=rel, size=len(raw), sha256=hashlib.sha256(raw).hexdigest())
    return record


def _write_catalogue(data_dir: Path, samples: List[Dict[str, Any]]) -> None:
    payload = {"schema": "ooxml-corpus/v1", "samples": samples}
    (data_dir / "ooxml_metadata.json").write_text(json.dumps(payload), encoding="utf-8")


@pytest.mark.parametrize(
    ("software_name", "label"),
    [
        ("Microsoft Word", "Microsoft Office"),
        ("Microsoft Excel", "Microsoft Office"),
        ("python-docx", "python-docx/openpyxl"),
        ("openpyxl", "python-docx/openpyxl"),
        ("LibreOffice Writer", "LibreOffice"),
        ("LibreOffice Calc", "LibreOffice"),
        ("WPS Office Writer", "WPS Office"),
        ("WPS Office Spreadsheets", "WPS Office"),
        ("Google Docs", "Google Docs/Sheets"),
        ("Google Sheets", "Google Docs/Sheets"),
    ],
)
def test_label_mapping_follows_preregistration(software_name: str, label: str) -> None:
    assert ev.label_for(software_name) == label


def test_unknown_software_name_is_rejected() -> None:
    with pytest.raises(ValueError, match="No preregistered label"):
        ev.label_for("Apple Pages")


def test_evaluate_counts_accuracy_confusion_and_coverage(tmp_path: Path) -> None:
    _python_docx_like(tmp_path / "s" / "py_06.docx", "06")
    _google_like(tmp_path / "s" / "g_04.docx", "04")
    _google_like(tmp_path / "s" / "mislabeled_05.docx", "05")
    _write_catalogue(
        tmp_path,
        [
            _sample(tmp_path, "s/py_06.docx", "python-docx"),
            _sample(tmp_path, "s/g_04.docx", "Google Docs"),
            _sample(tmp_path, "s/mislabeled_05.docx", "LibreOffice Writer"),
            _sample(tmp_path, "s/failed.docx", "WPS Office Writer", status="failed"),
        ],
    )

    report = ev.evaluate([tmp_path])

    summary = report["summary"]
    assert summary["evaluated"] == 3
    assert summary["correct"] == 2
    assert summary["accuracy"] == pytest.approx(2 / 3, abs=1e-4)
    assert summary["threshold"] == 0.95
    assert summary["meets_threshold"] is False
    assert report["confusion_matrix"]["LibreOffice"]["Google Docs/Sheets"] == 1
    assert report["confusion_matrix"]["python-docx/openpyxl"]["python-docx/openpyxl"] == 1
    assert report["per_label"]["Google Docs/Sheets"] == {"correct": 1, "total": 1}
    assert report["candidate_coverage"]["covered"] == 2
    assert [r["id"] for r in report["excluded"]] == ["s-failed"]
    assert report["excluded"][0]["status"] == "failed"
    assert summary["tampering_suspected"] == 0
    assert all(row["predictor"] == "cli" for row in report["samples"])


def test_ambiguous_and_unknown_count_as_wrong(tmp_path: Path) -> None:
    _python_docx_like(tmp_path / "a.docx", "a")
    _python_docx_like(tmp_path / "b.docx", "b")
    _write_catalogue(
        tmp_path,
        [_sample(tmp_path, "a.docx", "python-docx"), _sample(tmp_path, "b.docx", "openpyxl")],
    )

    def fake_predictor(path: Path) -> Dict[str, Any]:
        tie = [
            {"software": "python-docx/openpyxl", "score": 1.0},
            {"software": "WPS Office", "score": 1.0},
        ]
        if path.name == "a.docx":
            return {"status": "ambiguous", "predicted_software": None, "candidates": tie}
        return {
            "status": "unknown",
            "predicted_software": None,
            "candidates": [{"software": "WPS Office", "score": 0.2}],
        }

    report = ev.evaluate([tmp_path], predictor=fake_predictor, predictor_name="fake")

    assert report["summary"]["correct"] == 0
    assert report["confusion_matrix"]["python-docx/openpyxl"]["ambiguous"] == 1
    assert report["confusion_matrix"]["python-docx/openpyxl"]["unknown"] == 1
    assert report["candidate_coverage"]["covered"] == 1


def test_sha256_mismatch_aborts_evaluation(tmp_path: Path) -> None:
    _python_docx_like(tmp_path / "x.docx", "x")
    sample = _sample(tmp_path, "x.docx", "python-docx")
    sample["sha256"] = "0" * 64
    _write_catalogue(tmp_path, [sample])

    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        ev.evaluate([tmp_path])


def test_multiple_data_dirs_are_merged_and_unique_sha_reported(tmp_path: Path) -> None:
    first, second = tmp_path / "auto", tmp_path / "manual"
    _python_docx_like(first / "p.docx", "same")
    second.mkdir()
    (second / "p_copy.docx").write_bytes((first / "p.docx").read_bytes())
    _write_catalogue(first, [_sample(first, "p.docx", "python-docx")])
    _write_catalogue(second, [_sample(second, "p_copy.docx", "openpyxl")])

    report = ev.evaluate([first, second])

    assert report["summary"]["evaluated"] == 2
    assert report["unique_sha256"]["evaluated"] == 1
    assert len(report["catalogues"]) == 2
    assert all(len(c["sha256"]) == 64 for c in report["catalogues"])


def test_cli_writes_report_and_exits_zero(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    _python_docx_like(data_dir / "p.docx", "p")
    _write_catalogue(data_dir, [_sample(data_dir, "p.docx", "python-docx")])
    out = tmp_path / "report.json"

    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "experiments.evaluate_ooxml",
            "--data-dir",
            str(data_dir),
            "--output",
            str(out),
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )

    assert proc.returncode == 0, proc.stderr
    report = json.loads(out.read_text(encoding="utf-8"))
    assert report["summary"]["accuracy"] == 1.0
    assert report["summary"]["meets_threshold"] is True
    assert "preregistration" in report
    assert "accuracy 1/1" in proc.stdout


def test_cli_returns_two_on_input_error(tmp_path: Path) -> None:
    proc = subprocess.run(
        [sys.executable, "-m", "experiments.evaluate_ooxml", "--data-dir", str(tmp_path)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 2
    assert "ooxml_metadata.json" in proc.stderr
