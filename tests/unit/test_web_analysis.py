"""Unit tests for the web demo's analysis layer (pure functions, no HTTP)."""

import io
import zipfile

import pytest

from zip_fingerprint.web import analysis

PKG = b"http://schemas.openxmlformats.org/package/2006"


def make_zip(files, comment=b""):
    """Build an in-memory ZIP with Python's zipfile (Unix host, no extra fields)."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in files.items():
            zf.writestr(name, data)
        zf.comment = comment
    return buf.getvalue()


def test_structure_lists_entries_with_offsets_and_flags():
    data = make_zip({"a.txt": b"hello", "thư-mục/ệ.txt": b"x" * 50})
    out = analysis.analyze_bytes("demo.zip", data)

    s = out["structure"]
    assert s["file_size"] == len(data)
    assert s["eocd"]["total_entries"] == 2
    names = [e["name"] for e in s["entries"]]
    assert names == ["a.txt", "thư-mục/ệ.txt"]
    first, second = s["entries"]
    assert first["lfh_offset"] == 0
    assert first["data_start"] > first["lfh_offset"]
    assert first["data_end"] == first["data_start"] + first["compressed_size"]
    assert second["lfh_offset"] >= first["data_end"]
    assert first["made_by_os"] == first["version_made_by"] >> 8
    assert first["made_by_version"] == first["version_made_by"] & 0xFF
    assert first["utf8_flag"] is False
    assert second["utf8_flag"] is True
    assert s["central_directory"]["offset"] == s["eocd"]["cd_start_offset"]


def test_extra_fields_are_reported_with_id_and_name():
    buf = io.BytesIO()
    ntfs = (0x000A).to_bytes(2, "little") + (4).to_bytes(2, "little") + b"\0\0\0\0"
    with zipfile.ZipFile(buf, "w") as zf:
        info = zipfile.ZipInfo("n.txt")
        info.extra = ntfs
        zf.writestr(info, b"data")
    out = analysis.analyze_bytes("ntfs.zip", buf.getvalue())

    entry = out["structure"]["entries"][0]
    assert entry["cdh_extra"] == [{"id": "0x000A", "name": "NTFS", "size": 4}]
    assert entry["lfh_extra"] == [{"id": "0x000A", "name": "NTFS", "size": 4}]


def test_analysis_reports_both_catalogs_and_provenance():
    out = analysis.analyze_bytes("demo.zip", make_zip({"a.txt": b"hello"}))

    assert set(out["classification"]) == {"paper", "observed"}
    for verdict in out["classification"].values():
        assert verdict["decision"] in {"predicted", "AMBIGUOUS", "UNKNOWN"}
        assert isinstance(verdict["candidates"], list)
    assert "case1_mixed_fingerprints" in out["provenance"]["cases"]
    assert len(out["fingerprint"]["structural_hash"]) == 64
    assert len(out["sha256"]) == 64
    assert out["ooxml"] is None


@pytest.mark.parametrize(
    "candidates, decision, label, os_name",
    [
        ([], "UNKNOWN", None, None),
        (
            [{"target_os": "Windows", "application": "7-Zip", "confidence": 0.9}],
            "predicted",
            "Windows/7-Zip",
            "Windows",
        ),
        (
            [
                {"target_os": "Windows", "application": "7-Zip", "confidence": 0.8},
                {"target_os": "Windows", "application": "WinRAR", "confidence": 0.8},
            ],
            "AMBIGUOUS",
            None,
            "Windows",
        ),
        (
            [
                {"target_os": "Windows", "application": "7-Zip", "confidence": 0.8},
                {"target_os": "Windows", "application": "7-Zip", "confidence": 0.8},
            ],
            "predicted",
            "Windows/7-Zip",
            "Windows",
        ),
        (
            [
                {"target_os": "macOS", "application": "zip", "confidence": 0.5},
                {"target_os": "Ubuntu", "application": "zip", "confidence": 0.5},
            ],
            "AMBIGUOUS",
            None,
            None,
        ),
    ],
)
def test_decide_matches_evaluator_rules(candidates, decision, label, os_name):
    verdict = analysis.decide(candidates)
    assert verdict["decision"] == decision
    assert verdict["label"] == label
    assert verdict["os"] == os_name


def test_compare_reports_removed_entry_and_scope():
    before = make_zip({"keep.txt": b"k", "target.txt": b"t"})
    after = make_zip({"keep.txt": b"k"})
    out = analysis.compare_bytes(("before.zip", before), ("after.zip", after))

    assert out["baseline"]["removed"] == ["target.txt"]
    assert out["baseline"]["survivors"] == ["keep.txt"]
    assert out["baseline"]["case2_detected"] is False
    assert out["before"]["structure"]["eocd"]["total_entries"] == 2
    assert out["after"]["structure"]["eocd"]["total_entries"] == 1
    assert "case2_cascade_rewrite" in out["provenance"]["cases"]


def test_ooxml_on_non_opc_zip_is_reported_not_raised():
    out = analysis.ooxml_bytes("plain.zip", make_zip({"a.txt": b"x"}))
    assert out["is_opc_package"] is False


def test_ooxml_detects_minimal_docx():
    files = {
        "[Content_Types].xml": b'<?xml version="1.0"?><Types xmlns="'
        + PKG
        + b'/content-types"/>',
        "_rels/.rels": b'<?xml version="1.0"?><Relationships xmlns="'
        + PKG
        + b'/relationships"/>',
        "word/document.xml": b"<w:document/>",
    }
    out = analysis.ooxml_bytes("doc.docx", make_zip(files))
    assert out["is_opc_package"] is True
    assert "status" in out and "tampering" in out


def test_bmac_lookup_and_validation():
    out = analysis.bmac_lookup("EEER", "file", "0x000A")
    assert out["pattern"] == "EEER"
    assert isinstance(out["candidates"], list) and out["candidates"]
    with pytest.raises(ValueError):
        analysis.bmac_lookup("XXXX", "file", None)


def test_garbage_bytes_raise_analysis_error():
    with pytest.raises(analysis.AnalysisError):
        analysis.analyze_bytes("bad.zip", b"not a zip at all")


def test_ooxml_result_does_not_leak_temporary_path():
    out = analysis.ooxml_bytes("report.docx", make_zip({"a.txt": b"x"}))
    assert out["features"]["file_path"] == "report.docx"
