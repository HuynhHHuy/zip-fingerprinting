"""#78: the 0x7075 variant of WinRAR/WinZip applies only to legacy-encoded names (Table 6).

Pre-registration: docs/research/eval-002-b2-unicode-variant-preregistration.md, section 2.1.
"""

import io
import struct
import zlib

import pytest

from zip_fingerprint.classifier import AutomatedClassifier
from zip_fingerprint.extractor import StructuralFeatureExtractor
from zip_fingerprint.observed_rules import get_observed_catalog
from zip_fingerprint.parser import ZipBinaryParser
from zip_fingerprint.rules import get_all_rules

EFS = 0x0800


def stored_zip(entries):
    """A stored ZIP from (raw_name_bytes, gp_flag, payload); no extra fields."""
    local, central = b"", b""
    for raw, flag, payload in entries:
        crc = zlib.crc32(payload) & 0xFFFFFFFF
        offset = len(local)
        local += (
            struct.pack(
                "<IHHHHHIIIHH",
                0x04034B50,
                20,
                flag,
                0,
                0,
                0x21,
                crc,
                len(payload),
                len(payload),
                len(raw),
                0,
            )
            + raw
            + payload
        )
        central += (
            struct.pack(
                "<IHHHHHHIIIHHHHHII",
                0x02014B50,
                20,
                20,
                flag,
                0,
                0,
                0x21,
                crc,
                len(payload),
                len(payload),
                len(raw),
                0,
                0,
                0,
                0,
                0x20,
                offset,
            )
            + raw
        )
    eocd = struct.pack(
        "<IHHHHIIH", 0x06054B50, 0, 0, len(entries), len(entries), len(central), len(local), 0
    )
    return local + central + eocd


def subsidiary(data):
    archive = ZipBinaryParser(io.BytesIO(data)).parse()
    return StructuralFeatureExtractor(archive).extract()["subsidiary"]


# ----------------------------------------------------------------------------- extractor
def test_legacy_encoded_non_ascii_name_is_flagged():
    data = stored_zip([(b"a.txt", 0, b"A"), ("한글.txt".encode("cp949"), 0, b"K")])
    assert subsidiary(data)["legacy_encoded_non_ascii_names"] is True


def test_utf8_flagged_non_ascii_names_are_not_legacy_encoded():
    data = stored_zip([("bảng.txt".encode("utf-8"), EFS, b"V"), ("한글.txt".encode(), EFS, b"K")])
    assert subsidiary(data)["legacy_encoded_non_ascii_names"] is False


def test_ascii_names_are_not_legacy_encoded():
    assert subsidiary(stored_zip([(b"a.txt", 0, b"A")]))["legacy_encoded_non_ascii_names"] is False


# ----------------------------------------------------------------------------- rules
def test_only_paper_winrar_and_winzip_require_legacy_encoding_for_the_variant():
    flagged = {
        (r.target_os, r.application)
        for r in get_all_rules()
        if r.unicode_variant_requires_legacy_encoding
    }
    assert flagged == {("Windows", "WinRAR"), ("Windows", "WinZip")}


def test_observed_winzip_inherits_the_condition_from_the_paper_rule():
    winzip = [
        r for r in get_observed_catalog() if (r.target_os, r.application) == ("Windows", "WinZip")
    ]
    assert winzip and all(r.unicode_variant_requires_legacy_encoding for r in winzip)


# ----------------------------------------------------------------------------- classifier
def features(legacy, local=(), central=(0x000A,)):
    return {
        "high_weight": {
            "host_os": 0,
            "has_consistent_host_os": True,
            "data_descriptor_present": False,
            "local_extra_field_ids": list(local),
            "central_extra_field_ids": sorted(central),
            "central_extra_field_sequence": list(central),
            "local_extra_field_lengths": {},
            "central_extra_field_lengths": {},
        },
        "subsidiary": {"unicode_normalization": "NFC", "legacy_encoded_non_ascii_names": legacy},
        "summary": {"total_entries": 3},
    }


def variant_outcome(result, application):
    candidate = next(c for c in result if c.application == application)
    if any("unicode_extra_field_variant" in m for m in candidate.matched_rules):
        return "matched"
    if any("unicode_extra_field_variant" in n for n in candidate.notes):
        return "conflict"
    return "absent"


@pytest.mark.parametrize("application", ["WinRAR", "WinZip"])
def test_utf8_names_without_0x7075_match_winrar_and_winzip(application):
    result = AutomatedClassifier().classify(features(legacy=False))
    assert variant_outcome(result, application) == "matched"


@pytest.mark.parametrize("application", ["WinRAR", "WinZip"])
def test_legacy_names_without_0x7075_still_conflict_for_winrar_and_winzip(application):
    result = AutomatedClassifier().classify(features(legacy=True))
    assert variant_outcome(result, application) == "conflict"


def test_bandizip_still_expects_0x7075_for_utf8_names():
    result = AutomatedClassifier().classify(features(legacy=False))
    assert variant_outcome(result, "Bandizip") == "conflict"


def test_legacy_names_with_0x7075_keep_matching_winrar():
    observed = features(legacy=True, local=(0x7075,), central=(0x000A, 0x7075))
    assert variant_outcome(AutomatedClassifier().classify(observed), "WinRAR") == "matched"
