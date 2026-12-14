"""Unit tests for OOXMLFeatureExtractor and OPC package features (#49)."""

from __future__ import annotations

from pathlib import Path
import io
import json
import struct
from typing import Any, Callable
import zipfile

import pytest

from zip_fingerprint.cli import main as cli_main
from zip_fingerprint.ooxml import (
    DEFAULT_OOXML_RULES,
    MAX_XML_BYTES,
    OOXMLClassifier,
    OOXMLFeatureExtractor,
    OOXMLRule,
    OOXMLTamperingDetector,
    PYTHON_DOCX_DEFAULT_APP_XML_SHA256,
)
from zip_fingerprint.parser import ZipBinaryParser

_FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "ooxml"


def _write_opc_package(
    path: Path,
    *,
    doc_dir: str = "word",
    content_types_first: bool = True,
    app_xml: bytes | None = None,
    timestamps: tuple[tuple[int, int, int, int, int, int], ...] | None = None,
    compress_type: int = zipfile.ZIP_DEFLATED,
    extra: bytes = b"",
) -> Path:
    default_app = (
        b'<?xml version="1.0" encoding="UTF-8"?>'
        b"<Properties "
        b'xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties">'
        b"<Application>Microsoft Office Word</Application>"
        b"<AppVersion>16.0000</AppVersion>"
        b"</Properties>"
    )
    entries = [
        ("[Content_Types].xml", b"<Types/>"),
        ("_rels/.rels", b"<Relationships/>"),
        (f"{doc_dir}/document.xml", b"<doc/>"),
        ("docProps/app.xml", app_xml if app_xml is not None else default_app),
    ]
    if not content_types_first:
        entries = [entries[1], entries[2], entries[0], entries[3]]

    with zipfile.ZipFile(path, "w", compression=compress_type) as zf:
        for idx, (name, payload) in enumerate(entries):
            dt = (
                timestamps[idx]
                if timestamps and idx < len(timestamps)
                else (2026, 11, 30, 12, 0, 0)
            )
            info = zipfile.ZipInfo(name, date_time=dt)
            info.create_system = 0  # host MS-DOS as on Windows; zipfile uses 3 (Unix) on Linux
            info.compress_type = compress_type
            info.extra = extra
            zf.writestr(info, payload)
    return path


@pytest.mark.parametrize(
    ("doc_dir", "expected_type"),
    [("word", "word"), ("xl", "xl"), ("ppt", "ppt")],
)
def test_extract_detects_opc_package_and_document_type(
    tmp_path: Path, doc_dir: str, expected_type: str
) -> None:
    archive = _write_opc_package(tmp_path / f"sample.{expected_type}", doc_dir=doc_dir)
    vec = OOXMLFeatureExtractor(archive).extract()
    assert vec.is_opc_package is True
    assert vec.document_type == expected_type
    assert vec.content_types_index == 0
    assert vec.content_types_first is True
    assert vec.entry_count == 4
    assert vec.entry_group_order == ("[Content_Types].xml", "_rels", doc_dir, "docProps")


def test_extract_non_opc_zip_reports_unknown(tmp_path: Path) -> None:
    plain_zip = tmp_path / "plain.zip"
    with zipfile.ZipFile(plain_zip, "w") as zf:
        zf.writestr("notes.txt", b"hello")
    vec = OOXMLFeatureExtractor(plain_zip).extract()
    assert vec.is_opc_package is False
    assert vec.document_type == "unknown"
    assert vec.content_types_index is None
    assert vec.content_types_first is False


def test_extract_non_first_content_types_timestamps_and_extra_fields(tmp_path: Path) -> None:
    extra = struct.pack("<HH", 0x5455, 5) + b"\x01\x00\x00\x00\x00"
    ts = (
        (1980, 1, 1, 0, 0, 0),
        (1980, 1, 1, 0, 0, 0),
        (2026, 11, 30, 12, 0, 10),
        (2026, 11, 30, 12, 0, 20),
    )
    archive = _write_opc_package(
        tmp_path / "spread.docx",
        content_types_first=False,
        timestamps=ts,
        extra=extra,
    )
    vec = OOXMLFeatureExtractor(archive).extract()
    assert vec.content_types_index == 2
    assert vec.content_types_first is False
    assert vec.timestamps_identical is False
    assert vec.timestamp_dispersion_seconds is not None and vec.timestamp_dispersion_seconds > 0
    assert vec.has_dos_epoch_1980 is True
    assert vec.all_dos_epoch_1980 is False
    assert 0x5455 in vec.lfh_extra_field_ids
    assert 0x5455 in vec.cdh_extra_field_ids
    assert zipfile.ZIP_DEFLATED in vec.compression_methods
    assert 0 in vec.deflate_gp_flags


def test_extract_identical_1980_timestamps_and_data_descriptor(tmp_path: Path) -> None:
    archive = _write_opc_package(
        tmp_path / "epoch.docx",
        timestamps=((1980, 1, 1, 0, 0, 0),) * 4,
        compress_type=zipfile.ZIP_STORED,
    )
    raw = bytearray(archive.read_bytes())
    # Patch first LFH gp_bit_flag bit 3 (0x0008) to simulate streaming data descriptor flag.
    lfh_flag = struct.unpack_from("<H", raw, 6)[0]
    struct.pack_into("<H", raw, 6, lfh_flag | 0x0008)
    patched = tmp_path / "epoch_dd.docx"
    patched.write_bytes(raw)

    vec = OOXMLFeatureExtractor(patched).extract()
    assert vec.timestamps_identical is True
    assert vec.timestamp_dispersion_seconds == 0
    assert vec.all_dos_epoch_1980 is True
    assert vec.has_data_descriptor is True
    assert vec.data_descriptor_count >= 1
    assert vec.compression_methods == (zipfile.ZIP_STORED,)
    assert vec.deflate_gp_flags == ()


def test_extract_semantic_metadata_and_safe_xml_guards(tmp_path: Path) -> None:
    clean = _write_opc_package(tmp_path / "clean.docx")
    vec = OOXMLFeatureExtractor(clean).extract()
    assert vec.semantic_metadata.application == "Microsoft Office Word"
    assert vec.semantic_metadata.app_version == "16.0000"
    assert vec.semantic_metadata.mutable is True
    assert vec.semantic_metadata.parse_error is None

    dtd_app = b'<?xml version="1.0"?><!DOCTYPE foo [<!ENTITY x "1">]><Properties/>'
    dtd_doc = _write_opc_package(tmp_path / "dtd.docx", app_xml=dtd_app)
    vec_dtd = OOXMLFeatureExtractor(dtd_doc).extract()
    assert vec_dtd.semantic_metadata.application is None
    assert vec_dtd.semantic_metadata.parse_error is not None
    assert "DTD/ENTITY" in vec_dtd.semantic_metadata.parse_error

    huge_app = b"<Properties>" + (b"x" * (MAX_XML_BYTES + 10)) + b"</Properties>"
    huge_doc = _write_opc_package(tmp_path / "huge.docx", app_xml=huge_app)
    vec_huge = OOXMLFeatureExtractor(huge_doc).extract()
    assert vec_huge.semantic_metadata.application is None
    assert vec_huge.semantic_metadata.parse_error is not None
    assert "exceeds" in vec_huge.semantic_metadata.parse_error


def _damage_app_xml(path: Path, how: str) -> None:
    """Corrupt docProps/app.xml in place: invalid deflate data, or the encryption flag."""
    data = bytearray(path.read_bytes())
    with zipfile.ZipFile(path) as zf:
        info = zf.getinfo("docProps/app.xml")
    lfh = info.header_offset
    if how == "bad_deflate":
        name_len, extra_len = struct.unpack_from("<HH", data, lfh + 26)
        start = lfh + 30 + name_len + extra_len
        data[start : start + info.compress_size] = b"\xff" * info.compress_size
    else:  # set general-purpose bit 0 (encrypted) in the LFH and the CDH
        data[lfh + 6] |= 1
        cdh = data.find(b"PK\x01\x02" + bytes(data[lfh + 4 : lfh + 6]), lfh)
        while data[cdh + 46 : cdh + 46 + 16] != b"docProps/app.xml":
            cdh = data.find(b"PK\x01\x02", cdh + 4)
        data[cdh + 8] |= 1
    path.write_bytes(bytes(data))


@pytest.mark.parametrize("how", ["bad_deflate", "encrypted"])
def test_damaged_app_xml_is_reported_not_raised(tmp_path: Path, how: str) -> None:
    doc = _write_opc_package(tmp_path / f"{how}.docx")
    _damage_app_xml(doc, how)
    vec = OOXMLFeatureExtractor(doc).extract()
    assert vec.semantic_metadata.application is None
    assert vec.semantic_metadata.parse_error


def test_extract_is_deterministic_and_accepts_zip_archive_record(tmp_path: Path) -> None:
    archive = _write_opc_package(tmp_path / "det.docx")
    vec_a = OOXMLFeatureExtractor(archive).extract()
    vec_b = OOXMLFeatureExtractor(archive).extract()
    assert vec_a == vec_b
    assert vec_a.to_dict() == vec_b.to_dict()

    with ZipBinaryParser(archive) as parser:
        record = parser.parse()
    vec_rec = OOXMLFeatureExtractor(record).extract()
    assert vec_rec == vec_a


def test_classifier_identifies_unique_top_candidate_and_records_source(tmp_path: Path) -> None:
    archive = _write_opc_package(tmp_path / "pydocx.docx")
    vec = OOXMLFeatureExtractor(archive).extract()
    res = OOXMLClassifier().classify(vec)
    assert res.status == "classified"
    assert res.predicted_software == "python-docx/openpyxl"
    assert "not a calibrated probability" in res.score_note
    assert all(c.rule_source for c in res.candidates)


def test_classifier_keeps_ties_as_ambiguous(tmp_path: Path) -> None:
    archive = _write_opc_package(tmp_path / "tie.docx")
    vec = OOXMLFeatureExtractor(archive).extract()
    tied_rules = (
        OOXMLRule(software="ToolA", source="test-rule-a", content_types_first=True),
        OOXMLRule(software="ToolB", source="test-rule-b", content_types_first=True),
    )
    res = OOXMLClassifier(rules=tied_rules).classify(vec)
    assert res.status == "ambiguous"
    assert res.predicted_software is None
    assert len(res.candidates) == 2


def test_classifier_returns_not_opc_for_plain_zip(tmp_path: Path) -> None:
    plain = tmp_path / "plain.zip"
    with zipfile.ZipFile(plain, "w") as zf:
        zf.writestr("a.txt", b"hello")
    vec = OOXMLFeatureExtractor(plain).extract()
    res = OOXMLClassifier().classify(vec)
    assert res.status == "not_opc"
    assert res.predicted_software is None
    assert res.candidates == ()


def test_cli_ooxml_json_text_output_and_errors(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    archive = _write_opc_package(tmp_path / "cli.docx")
    out_json = tmp_path / "report.json"

    rc_json = cli_main(["ooxml", str(archive), "--format", "json", "--output", str(out_json)])
    assert rc_json == 0
    payload = json.loads(out_json.read_text(encoding="utf-8"))
    assert payload["status"] == "classified"
    assert payload["predicted_software"] == "python-docx/openpyxl"

    rc_text = cli_main(["ooxml", str(archive), "--format", "text"])
    assert rc_text == 0
    captured = capsys.readouterr()
    assert "Predicted Software: python-docx/openpyxl" in captured.out
    assert captured.err == ""

    rc_missing = cli_main(["ooxml", str(tmp_path / "missing.docx")])
    assert rc_missing == 1
    assert "does not exist" in capsys.readouterr().err

    rc_alias = cli_main(["ooxml", str(archive), "--output", str(archive)])
    assert rc_alias == 1
    assert "must not be an input ZIP" in capsys.readouterr().err


def test_tampering_detector_flags_zipfile_repack_and_spoofed_app_xml(tmp_path: Path) -> None:
    # Scenario (a)/(c): python zipfile structure while docProps/app.xml claims Microsoft Word.
    archive = _write_opc_package(tmp_path / "repacked_zipfile.docx")
    vec = OOXMLFeatureExtractor(archive).extract()
    report = OOXMLTamperingDetector().analyze(vec)
    assert report.tampering_suspected is True
    codes = {w.code for w in report.warnings}
    assert "app_xml_structure_mismatch" in codes
    assert all(w.basis for w in report.warnings)
    assert "rewrites the entire OOXML archive consistently" in report.limitation_note


def test_tampering_detector_flags_archiver_repack_and_mixed_timestamps(tmp_path: Path) -> None:
    # Scenario (b): 7-Zip-like NTFS 0x000A extra field + mixed 1980 / 2026 timestamps.
    ntfs_extra = struct.pack("<HH", 0x000A, 4) + b"\x00\x00\x00\x00"
    ts = (
        (1980, 1, 1, 0, 0, 0),
        (1980, 1, 1, 0, 0, 0),
        (2026, 12, 1, 10, 0, 0),
        (2026, 12, 1, 10, 0, 2),
    )
    archive = _write_opc_package(tmp_path / "repacked_7zip.docx", timestamps=ts, extra=ntfs_extra)
    vec = OOXMLFeatureExtractor(archive).extract()
    report = OOXMLTamperingDetector().analyze(vec)
    assert report.tampering_suspected is True
    codes = {w.code for w in report.warnings}
    assert "archiver_repack_signature" in codes
    assert "mixed_dos_epoch_1980" in codes


def test_tampering_detector_clean_when_consistent_rewrite(tmp_path: Path) -> None:
    # Consistent python-docx-like structure + matching app.xml -> no trace detected.
    py_app = (
        b'<?xml version="1.0" encoding="UTF-8"?>'
        b"<Properties "
        b'xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties">'
        b"<Application>python-docx</Application>"
        b"</Properties>"
    )
    archive = _write_opc_package(tmp_path / "consistent.docx", app_xml=py_app)
    vec = OOXMLFeatureExtractor(archive).extract()
    report = OOXMLTamperingDetector().analyze(vec)
    assert report.tampering_suspected is False
    assert report.warnings == ()


def test_tampering_detector_recognizes_openpyxl_microsoft_compatible_app_string(
    tmp_path: Path,
) -> None:
    openpyxl_app = (
        b'<?xml version="1.0" encoding="UTF-8"?>'
        b"<Properties "
        b'xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties">'
        b"<Application>Microsoft Excel Compatible / Openpyxl 3.1.5</Application>"
        b"</Properties>"
    )
    archive = _write_opc_package(tmp_path / "openpyxl.xlsx", doc_dir="xl", app_xml=openpyxl_app)
    vec = OOXMLFeatureExtractor(archive).extract()
    report = OOXMLTamperingDetector().analyze(vec)
    assert report.tampering_suspected is False
    assert report.warnings == ()


# --- #50: observed rules from the development set (docs/research/ooxml-050-preregistration.md) ---


class _NonSeekableWriter(io.RawIOBase):
    """Write-only stream without seek so zipfile emits data descriptors (streaming mode)."""

    def __init__(self, handle: Any) -> None:
        self._handle = handle

    def writable(self) -> bool:
        return True

    def seekable(self) -> bool:
        return False

    def write(self, data: Any) -> int:
        return int(self._handle.write(data))


def _patch_gp_flags(path: Path, bits: int) -> None:
    """OR ``bits`` into the general purpose flag of every LFH and CDH."""
    raw = bytearray(path.read_bytes())
    for signature, flag_offset in ((b"PK\x03\x04", 6), (b"PK\x01\x02", 8)):
        start = 0
        while (idx := raw.find(signature, start)) != -1:
            flag = struct.unpack_from("<H", raw, idx + flag_offset)[0]
            struct.pack_into("<H", raw, idx + flag_offset, flag | bits)
            start = idx + 4
    path.write_bytes(bytes(raw))


def _write_streamed_package(path: Path, *, with_docprops: bool) -> Path:
    """LibreOffice/Google-like: data descriptors, [Content_Types].xml last."""
    names = ["word/document.xml", "_rels/.rels"]
    if with_docprops:
        names.insert(1, "docProps/core.xml")
    names.append("[Content_Types].xml")
    with open(path, "wb") as raw:
        with zipfile.ZipFile(_NonSeekableWriter(raw), "w") as zf:
            for name in names:
                info = zipfile.ZipInfo(name, date_time=(2026, 12, 8, 1, 2, 4))
                info.create_system = 0  # host MS-DOS as on Windows; zipfile uses 3 (Unix) on Linux
                info.compress_type = zipfile.ZIP_DEFLATED
                zf.writestr(info, b"<x/>")
    return path


def _write_wps_like_package(path: Path) -> Path:
    """WPS-like: [Content_Types].xml first, mix of stored and deflated entries."""
    entries = [
        ("[Content_Types].xml", zipfile.ZIP_DEFLATED),
        ("_rels/.rels", zipfile.ZIP_DEFLATED),
        ("docProps/app.xml", zipfile.ZIP_DEFLATED),
        ("word/document.xml", zipfile.ZIP_DEFLATED),
        ("word/media/image1.png", zipfile.ZIP_STORED),
    ]
    with zipfile.ZipFile(path, "w") as zf:
        for name, method in entries:
            info = zipfile.ZipInfo(name, date_time=(2012, 7, 2, 9, 52, 14))
            info.create_system = 0  # host MS-DOS as on Windows; zipfile uses 3 (Unix) on Linux
            info.compress_type = method
            zf.writestr(info, b"<x/>")
    return path


def _write_ms_office_like_package(path: Path) -> Path:
    """MS Office-like: version_made_by 45, 1980 timestamps, 0xA220 extra, deflate flags 6."""
    growth_hint = struct.pack("<HH", 0xA220, 4) + b"\x00\x00\x00\x00"
    with zipfile.ZipFile(path, "w") as zf:
        for name in ("[Content_Types].xml", "_rels/.rels", "word/document.xml", "docProps/app.xml"):
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.create_system = 0  # host MS-DOS as on Windows; zipfile uses 3 (Unix) on Linux
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_version = 45
            info.extra = growth_hint
            zf.writestr(info, b"<x/>")
    _patch_gp_flags(path, 0x0006)
    return path


def test_extract_reports_docprops_part_presence(tmp_path: Path) -> None:
    with_props = _write_opc_package(tmp_path / "props.docx")
    without_props = _write_streamed_package(tmp_path / "noprops.docx", with_docprops=False)

    vec_with = OOXMLFeatureExtractor(with_props).extract()
    vec_without = OOXMLFeatureExtractor(without_props).extract()

    assert vec_with.has_docprops_part is True
    assert vec_without.has_docprops_part is False
    assert vec_with.to_dict()["has_docprops_part"] is True
    assert vec_without.to_dict()["has_docprops_part"] is False


def test_rule_scores_version_made_by_compression_and_docprops(tmp_path: Path) -> None:
    vec = OOXMLFeatureExtractor(_write_wps_like_package(tmp_path / "wps.docx")).extract()
    rule = OOXMLRule(
        software="X",
        source="test",
        expected_version_made_by=(20,),
        expected_compression_methods=(0, 8),
        has_docprops_part=False,
    )
    res = OOXMLClassifier(rules=(rule,)).classify(vec)
    cand = res.candidates[0]
    assert "version_made_by_values=[20]" in cand.matched_signals
    assert "compression_methods=[0, 8]" in cand.matched_signals
    assert "has_docprops_part=False" in cand.mismatched_signals
    assert cand.score == pytest.approx(2 / 3, abs=1e-4)


def test_default_rules_cover_five_labels_with_development_set_sources() -> None:
    labels = [r.software for r in DEFAULT_OOXML_RULES]
    assert sorted(labels) == sorted(
        [
            "Microsoft Office",
            "python-docx/openpyxl",
            "WPS Office",
            "LibreOffice",
            "Google Docs/Sheets",
        ]
    )
    for rule in DEFAULT_OOXML_RULES:
        assert "hypothesis" not in rule.source
        assert "ooxml-050-preregistration.md" in rule.source


@pytest.mark.parametrize(
    ("builder", "expected"),
    [
        (lambda p: _write_ms_office_like_package(p), "Microsoft Office"),
        (lambda p: _write_opc_package(p), "python-docx/openpyxl"),
        (lambda p: _write_wps_like_package(p), "WPS Office"),
        (lambda p: _write_streamed_package(p, with_docprops=True), "LibreOffice"),
        (lambda p: _write_streamed_package(p, with_docprops=False), "Google Docs/Sheets"),
    ],
)
def test_default_rules_classify_each_observed_structure(
    tmp_path: Path, builder: Callable[[Path], Path], expected: str
) -> None:
    vec = OOXMLFeatureExtractor(builder(tmp_path / "sample.docx")).extract()
    res = OOXMLClassifier().classify(vec)
    assert res.status == "classified"
    assert res.predicted_software == expected
    assert res.candidates[0].score == 1.0


# --- #72: python-docx default template app.xml ------------------------------------------


def _python_docx_template_app_xml() -> bytes:
    return (_FIXTURES / "python_docx_default_app.xml").read_bytes()


def test_python_docx_template_fixture_matches_registered_hash() -> None:
    import hashlib

    digest = hashlib.sha256(_python_docx_template_app_xml()).hexdigest()
    assert digest == PYTHON_DOCX_DEFAULT_APP_XML_SHA256
    assert digest.startswith("be664981c3141cdd")


def test_semantic_metadata_records_app_xml_sha256(tmp_path: Path) -> None:
    import hashlib

    app = _python_docx_template_app_xml()
    archive = _write_opc_package(tmp_path / "pd.docx", app_xml=app)
    vec = OOXMLFeatureExtractor(archive).extract()
    assert vec.semantic_metadata.sha256 == hashlib.sha256(app).hexdigest()
    assert vec.to_dict()["semantic_metadata"]["sha256"] == hashlib.sha256(app).hexdigest()


def test_semantic_metadata_sha256_absent_without_app_xml(tmp_path: Path) -> None:
    archive = tmp_path / "noapp.docx"
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", b"<Types/>")
        zf.writestr("word/document.xml", b"<doc/>")
    vec = OOXMLFeatureExtractor(archive).extract()
    assert vec.semantic_metadata.sha256 is None


def test_tampering_detector_notes_python_docx_default_template(tmp_path: Path) -> None:
    archive = _write_opc_package(tmp_path / "pd.docx", app_xml=_python_docx_template_app_xml())
    vec = OOXMLFeatureExtractor(archive).extract()
    cls = OOXMLClassifier().classify(vec)
    assert cls.predicted_software == "python-docx/openpyxl"
    report = OOXMLTamperingDetector().analyze(vec, cls)
    assert report.tampering_suspected is False
    assert report.warnings == ()
    assert [n.code for n in report.notes] == ["app_xml_library_default_template"]
    assert PYTHON_DOCX_DEFAULT_APP_XML_SHA256 in report.notes[0].basis
    assert report.to_dict()["notes"][0]["code"] == "app_xml_library_default_template"


def test_tampering_detector_flags_template_app_xml_with_one_byte_changed(tmp_path: Path) -> None:
    app = _python_docx_template_app_xml().replace(b"<Words>0</Words>", b"<Words>9</Words>")
    archive = _write_opc_package(tmp_path / "pd_edit.docx", app_xml=app)
    report = OOXMLTamperingDetector().analyze(OOXMLFeatureExtractor(archive).extract())
    assert report.tampering_suspected is True
    assert {w.code for w in report.warnings} == {"app_xml_structure_mismatch"}
    assert report.notes == ()


def test_tampering_detector_still_flags_word_app_xml_on_python_structure(tmp_path: Path) -> None:
    # Scenario (a) of #51: Word app.xml rewritten by a script keeps the mismatch warning.
    archive = _write_opc_package(tmp_path / "a.docx")
    report = OOXMLTamperingDetector().analyze(OOXMLFeatureExtractor(archive).extract())
    assert report.tampering_suspected is True
    assert report.notes == ()


def test_template_note_keeps_other_structural_warnings(tmp_path: Path) -> None:
    ts = (
        (1980, 1, 1, 0, 0, 0),
        (2026, 12, 8, 10, 0, 0),
        (2026, 12, 8, 10, 0, 0),
        (2026, 12, 8, 10, 0, 0),
    )
    archive = _write_opc_package(
        tmp_path / "pd_mixed.docx", app_xml=_python_docx_template_app_xml(), timestamps=ts
    )
    report = OOXMLTamperingDetector().analyze(OOXMLFeatureExtractor(archive).extract())
    assert report.tampering_suspected is True
    assert {w.code for w in report.warnings} == {"mixed_dos_epoch_1980"}
    assert [n.code for n in report.notes] == ["app_xml_library_default_template"]


def test_template_app_xml_on_non_python_structure_gets_no_note(tmp_path: Path) -> None:
    archive = _write_ms_office_like_package(tmp_path / "ms.docx")
    # Replace app.xml with the template bytes while keeping the MS Office-like structure.
    rewritten = tmp_path / "ms_template.docx"
    with zipfile.ZipFile(archive) as src, zipfile.ZipFile(rewritten, "w") as dst:
        for info in src.infolist():
            data = src.read(info.filename)
            if info.filename == "docProps/app.xml":
                data = _python_docx_template_app_xml()
            dst.writestr(info, data)
    _patch_gp_flags(rewritten, 0x0006)
    vec = OOXMLFeatureExtractor(rewritten).extract()
    cls = OOXMLClassifier().classify(vec)
    assert cls.predicted_software == "Microsoft Office"
    report = OOXMLTamperingDetector().analyze(vec, cls)
    assert report.notes == ()
    assert report.tampering_suspected is False


def test_tampering_report_to_dict_always_has_notes(tmp_path: Path) -> None:
    archive = _write_opc_package(tmp_path / "a.docx")
    payload = OOXMLTamperingDetector().analyze(OOXMLFeatureExtractor(archive).extract()).to_dict()
    assert payload["notes"] == []


def test_cli_ooxml_reports_template_note(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    archive = _write_opc_package(tmp_path / "pd.docx", app_xml=_python_docx_template_app_xml())
    assert cli_main(["ooxml", str(archive), "--format", "json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["tampering"]["tampering_suspected"] is False
    assert payload["tampering"]["notes"][0]["code"] == "app_xml_library_default_template"
    assert payload["features"]["semantic_metadata"]["sha256"] == PYTHON_DOCX_DEFAULT_APP_XML_SHA256

    assert cli_main(["ooxml", str(archive), "--format", "text"]) == 0
    out = capsys.readouterr().out
    assert "Tampering Suspected: False" in out
    assert "Note: [app_xml_library_default_template]" in out
