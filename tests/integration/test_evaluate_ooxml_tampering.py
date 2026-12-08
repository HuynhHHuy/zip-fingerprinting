"""Tests for experiments/evaluate_ooxml_tampering.py (#72)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Dict
import zipfile

import pytest

from experiments import evaluate_ooxml_tampering as et


def _zip(path: Path, payload: bytes = b"<doc/>") -> Path:
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("[Content_Types].xml", b"<Types/>")
        zf.writestr("word/document.xml", payload)
    return path


def _catalogue(data_dir: Path, names: list[str], software: str = "python-docx") -> Path:
    corpus = data_dir / "ooxml_corpus" / "run-1"
    corpus.mkdir(parents=True)
    samples: list[dict[str, Any]] = []
    for name in names:
        p = _zip(corpus / name, name.encode())
        samples.append(
            {
                "id": name,
                "software": {"name": software, "version": "1"},
                "status": "generated",
                "path": f"ooxml_corpus/run-1/{name}",
                "sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
            }
        )
    samples.append(
        {"id": "skipped-1", "software": {"name": software}, "status": "skipped", "path": None}
    )
    (data_dir / "ooxml_metadata.json").write_text(
        json.dumps({"schema": "ooxml-corpus/v1", "samples": samples}), encoding="utf-8"
    )
    return data_dir


def _fake(flagged: set[str]) -> et.Predictor:
    def predict(path: Path) -> Dict[str, Any]:
        suspected = path.name in flagged
        return {
            "status": "classified",
            "predicted_software": "python-docx/openpyxl",
            "tampering": {
                "tampering_suspected": suspected,
                "warnings": [{"code": "app_xml_structure_mismatch"}] if suspected else [],
                "notes": [] if suspected else [{"code": "app_xml_library_default_template"}],
            },
        }

    return predict


def test_parse_group_spec() -> None:
    g = et.parse_group("T1=clean:/data/t1")
    assert (g.name, g.expect, g.path) == ("T1", "clean", Path("/data/t1"))
    for bad in ("T1:/x", "T1=maybe:/x", "=clean:/x", "T1=clean:"):
        with pytest.raises(ValueError):
            et.parse_group(bad)


def test_evaluate_counts_groups_and_criteria(tmp_path: Path) -> None:
    t1 = _catalogue(tmp_path / "t1", ["python_docx_11.docx", "python_docx_12.docx"])
    va = tmp_path / "va"
    va.mkdir()
    _zip(va / "va_a.docx")
    _zip(va / "va_b.docx")
    (va / "notes.txt").write_text("ignored", encoding="utf-8")
    ve = tmp_path / "ve"
    ve.mkdir()
    _zip(ve / "ve_a.docx")

    report = et.evaluate(
        [
            et.Group("T1", "clean", t1),
            et.Group("Va", "tampered", va),
            et.Group("Ve", "report", ve),
        ],
        predictor=_fake({"va_a.docx", "va_b.docx"}),
        predictor_name="fake",
    )
    groups = report["groups"]
    assert groups["T1"] == {
        "expect": "clean",
        "total": 2,
        "suspected": 0,
        "meets": True,
        "excluded": 1,
        "warning_codes": {},
        "note_codes": {"app_xml_library_default_template": 2},
    }
    assert groups["Va"]["suspected"] == 2 and groups["Va"]["meets"] is True
    assert groups["Ve"]["meets"] is None
    assert report["summary"] == {"criteria_met": True, "evaluated": 5}
    assert report["preregistration"] == "docs/research/ooxml-072-preregistration.md"
    assert [s["file"] for s in report["samples"]][:2] == [
        "python_docx_11.docx",
        "python_docx_12.docx",
    ]
    assert all(len(s["sha256"]) == 64 for s in report["samples"])


def test_evaluate_fails_criteria_on_false_positive_or_miss(tmp_path: Path) -> None:
    t1 = _catalogue(tmp_path / "t1", ["python_docx_11.docx"])
    va = tmp_path / "va"
    va.mkdir()
    _zip(va / "va_a.docx")
    report = et.evaluate(
        [et.Group("T1", "clean", t1), et.Group("Va", "tampered", va)],
        predictor=_fake({"python_docx_11.docx"}),
    )
    assert report["groups"]["T1"]["meets"] is False
    assert report["groups"]["Va"]["meets"] is False
    assert report["summary"]["criteria_met"] is False


def test_evaluate_rejects_hash_mismatch_and_empty_group(tmp_path: Path) -> None:
    t1 = _catalogue(tmp_path / "t1", ["python_docx_11.docx"])
    _zip(t1 / "ooxml_corpus" / "run-1" / "python_docx_11.docx", b"changed")
    with pytest.raises(ValueError, match="SHA-256"):
        et.evaluate([et.Group("T1", "clean", t1)], predictor=_fake(set()))
    empty = tmp_path / "empty"
    empty.mkdir()
    with pytest.raises(ValueError, match="no samples"):
        et.evaluate([et.Group("E", "clean", empty)], predictor=_fake(set()))


def test_cli_writes_report_and_exit_codes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    va = tmp_path / "va"
    va.mkdir()
    _zip(va / "va_a.docx")
    out = tmp_path / "report.json"
    rc = et.main(["--group", f"Va=tampered:{va}", "--output", str(out)])
    assert rc == 0
    report = json.loads(out.read_text(encoding="utf-8"))
    # Through the real CLI, a bare zipfile-made package with no app.xml is not flagged.
    assert report["groups"]["Va"]["suspected"] == 0
    assert report["summary"]["criteria_met"] is False
    assert "Va: 0/1 suspected" in capsys.readouterr().out
    assert et.main(["--group", "bad", "--output", str(out)]) == 2
