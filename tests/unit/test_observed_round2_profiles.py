"""Round-2 observed profiles for #22 (#74).

Values come from docs/research/eval-002-round2-preregistration.md §2-§3: P1 is Windows 11
"Send to -> Compressed (zipped) folder", P2 is Bandizip 6.29 ``bc.exe`` without 0x000A.
Archives are built byte by byte; expected labels are written by hand from that document.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
import io
import struct
from typing import List, Optional, Tuple
import zlib

from zip_fingerprint.classifier import AutomatedClassifier
from zip_fingerprint.constants import (
    SIG_CENTRAL_DIRECTORY_HEADER,
    SIG_END_OF_CENTRAL_DIRECTORY,
    SIG_LOCAL_FILE_HEADER,
)
from zip_fingerprint.extractor import StructuralFeatureExtractor
from zip_fingerprint.observed_rules import (
    ROUND2_PROFILES,
    WINDOWS_CREATION_PROFILES,
    get_observed_catalog,
)
from zip_fingerprint.parser import ZipBinaryParser
from zip_fingerprint.rules import RULES_WINDOWS_7ZIP, RULES_WINDOWS_WINRAR, get_all_rules

MTIME = 1796700000


def _ux(uid: int, gid: int) -> bytes:
    payload = struct.pack("<BBIBI", 1, 4, uid, 4, gid)
    return struct.pack("<HH", 0x7875, len(payload)) + payload


def _ut(full: bool) -> bytes:
    payload = struct.pack("<BIII", 7, MTIME, MTIME, MTIME) if full else struct.pack("<BI", 1, MTIME)
    return struct.pack("<HH", 0x5455, len(payload)) + payload


def _up(name: str) -> bytes:
    raw = name.encode("utf-8")
    payload = struct.pack("<BI", 1, zlib.crc32(raw)) + raw
    return struct.pack("<HH", 0x7075, len(payload)) + payload


@dataclass
class Entry:
    name: str
    local_extra: bytes = b""
    central_extra: bytes = b""
    descriptor: bool = False
    flags: int = 0
    external: int = 0x20


def build(entries: List[Entry], made_by: int) -> bytes:
    buf = io.BytesIO()
    rows: List[Tuple[Entry, bytes, bytes, int, int, int]] = []
    for e in entries:
        is_dir = e.name.endswith("/")
        data = b"" if is_dir else f"payload {e.name}".encode("utf-8")
        method = 0 if is_dir else 8
        stored = data if method == 0 else zlib.compress(data)[2:-4]
        flags = e.flags | (0x0008 if e.descriptor else 0)
        raw = e.name.encode("utf-8")
        offset = buf.tell()
        crc = zlib.crc32(data)
        sizes = (crc, len(stored), len(data))
        local_crc, local_csize, local_usize = (0, 0, 0) if e.descriptor else sizes
        buf.write(
            struct.pack(
                "<IHHHHHIIIHH",
                SIG_LOCAL_FILE_HEADER,
                20,
                flags,
                method,
                0x5B9F,
                0x522B,
                local_crc,
                local_csize,
                local_usize,
                len(raw),
                len(e.local_extra),
            )
        )
        buf.write(raw + e.local_extra + stored)
        if e.descriptor:
            buf.write(struct.pack("<IIII", 0x08074B50, crc, len(stored), len(data)))
        rows.append((e, raw, stored, crc, offset, flags))
    cd_offset = buf.tell()
    for e, raw, stored, crc, offset, flags in rows:
        is_dir = e.name.endswith("/")
        data_len = 0 if is_dir else len(f"payload {e.name}".encode("utf-8"))
        buf.write(
            struct.pack(
                "<IHHHHHHIIIHHHHHII",
                SIG_CENTRAL_DIRECTORY_HEADER,
                made_by,
                20,
                flags,
                0 if is_dir else 8,
                0x5B9F,
                0x522B,
                crc,
                len(stored),
                data_len,
                len(raw),
                len(e.central_extra),
                0,
                0,
                0,
                e.external,
                offset,
            )
        )
        buf.write(raw + e.central_extra)
    cd_size = buf.tell() - cd_offset
    buf.write(
        struct.pack(
            "<IHHHHIIH",
            SIG_END_OF_CENTRAL_DIRECTORY,
            0,
            0,
            len(rows),
            len(rows),
            cd_size,
            cd_offset,
            0,
        )
    )
    return buf.getvalue()


NAMES = ["root/", "root/sub/", "root/a.txt", "root/sub/b.txt"]


def send_to_win11() -> bytes:
    """Host 3 / 788, data descriptor on deflate entries, 0x7875 then 0x5455 (CDH length 5)."""
    entries = []
    for name in NAMES:
        is_dir = name.endswith("/")
        entries.append(
            Entry(
                name,
                local_extra=_ux(0, 0) + _ut(full=True),
                central_extra=_ux(0, 0) + _ut(full=False),
                descriptor=not is_dir,
                external=(0o40777 << 16) if is_dir else (0o100666 << 16),
            )
        )
    return build(entries, made_by=788)


def gnome_files() -> bytes:
    """Same host and descriptor, but 0x5455 then 0x7875, CDH 0x5455 length 13, uid/gid 1000."""
    entries = []
    for name in NAMES:
        is_dir = name.endswith("/")
        extra = _ut(full=True) + _ux(1000, 1000)
        entries.append(
            Entry(
                name,
                local_extra=extra,
                central_extra=extra,
                descriptor=not is_dir,
                external=(0o40755 << 16) if is_dir else (0o100644 << 16),
            )
        )
    return build(entries, made_by=788)


def bandizip_629(unicode_name: Optional[str] = "root/문서.txt") -> bytes:
    """Host 0 / 20, no 0x000A; 0x7075 and the UTF-8 flag only on a non-ASCII name."""
    entries = [Entry(n, external=0x10 if n.endswith("/") else 0x20) for n in NAMES]
    if unicode_name is not None:
        entries.append(
            Entry(
                unicode_name,
                local_extra=_up(unicode_name),
                central_extra=_up(unicode_name),
                flags=0x0800,
            )
        )
    return build(entries, made_by=20)


def zipfldr_ascii() -> bytes:
    """Classic zipfldr: host 0 / 20, no extra fields, no root folder entry."""
    names = [n for n in NAMES if n != "root/"]
    return build([Entry(n, external=0x10 if n.endswith("/") else 0x20) for n in names], 20)


def features_of(data: bytes):
    with ZipBinaryParser(data) as parser:
        archive = parser.parse()
    return StructuralFeatureExtractor(archive).extract()


def labels(candidates) -> List[Tuple[str, str]]:
    if not candidates:
        return []
    best = max(c.confidence for c in candidates)
    return sorted({(c.target_os, c.application) for c in candidates if c.confidence == best})


def observed(data: bytes):
    return AutomatedClassifier(rules=get_observed_catalog()).classify(features_of(data))


def paper(data: bytes):
    return AutomatedClassifier().classify(features_of(data))


# ----------------------------------------------------------------------------- profile values
def test_round2_profile_values_match_preregistration():
    p1, p2 = (p.rule for p in ROUND2_PROFILES)
    assert (p1.target_os, p1.application, p1.host_os_code) == ("Windows", "Compressed folder", 3)
    assert p1.data_descriptor_required is True
    assert p1.local_extra_ids == (0x7875, 0x5455) and p1.central_extra_ids == (0x7875, 0x5455)
    assert p1.local_extra_ids_unicode == () and p1.central_extra_ids_unicode == ()
    assert p1.central_extra_sequence == (0x7875, 0x5455)
    assert (p1.extra_5455_length_local, p1.extra_5455_length_central) == (13, 5)
    assert p1.default_uid_gid == (0, 0)
    assert p1.nanosecond_pattern is None and p1.unicode_normalization is None
    assert p1.double_zipping_behavior is True and p1.root_folder_header_exists is None
    assert (p1.version_made_by, p1.directory_extract_version) == (788, 20)
    assert (p1.deflate_option_flags, p1.file_external_attributes_zero) == (0, False)
    assert p1.catalog == "observed"

    assert (p2.target_os, p2.application, p2.host_os_code) == ("Windows", "Bandizip", 0)
    assert p2.data_descriptor_required is False
    assert p2.local_extra_ids == () and p2.central_extra_ids == ()
    assert p2.local_extra_ids_unicode == (0x7075,) and p2.central_extra_ids_unicode == (0x7075,)
    assert p2.central_extra_sequence == (0x7075,)
    assert p2.extra_5455_length_local is None and p2.default_uid_gid is None
    assert p2.nanosecond_pattern is None and p2.unicode_normalization == "NFC"
    assert p2.double_zipping_behavior is True and p2.root_folder_header_exists is True
    assert (p2.version_made_by, p2.directory_extract_version) == (20, 20)
    assert (p2.deflate_option_flags, p2.file_external_attributes_zero) == (0, False)
    assert p2.catalog == "observed"

    for profile in ROUND2_PROFILES:
        prereg = profile.source["preregistration"]
        assert prereg == "docs/research/eval-002-round2-preregistration.md"
        assert profile.source["measured_on"]


def test_round2_profiles_are_added_next_to_round1_profiles():
    catalog = get_observed_catalog()
    round1 = [p.rule for p in WINDOWS_CREATION_PROFILES]
    round2 = [p.rule for p in ROUND2_PROFILES]
    for rule in round1 + round2:
        assert rule in catalog
    assert len(catalog) == len(get_all_rules()) + 1 + len(round2)
    envs = [(r.target_os, r.application) for r in catalog]
    duplicated = sorted({e for e in envs if envs.count(e) > 1})
    assert duplicated == [("Windows", "Bandizip"), ("Windows", "Compressed folder")]


# ----------------------------------------------------------------------------- classification
def test_send_to_win11_is_compressed_folder_only_with_round2():
    assert observed(send_to_win11()) and labels(observed(send_to_win11())) == [
        ("Windows", "Compressed folder")
    ]
    assert paper(send_to_win11()) == []


def test_gnome_files_is_not_taken_by_send_to_profile():
    assert labels(observed(gnome_files())) == [("Ubuntu", "Compress")]
    assert labels(paper(gnome_files())) == [("Ubuntu", "Compress")]


def test_bandizip_629_is_bandizip_only_with_round2():
    assert labels(observed(bandizip_629())) == [("Windows", "Bandizip")]
    assert paper(bandizip_629()) == []


def test_classic_zipfldr_keeps_compressed_folder():
    assert labels(observed(zipfldr_ascii())) == [("Windows", "Compressed folder")]


def test_windows_rule_with_unix_host_byte_is_a_candidate():
    candidates = observed(send_to_win11())
    assert {c.target_os for c in candidates} == {"Windows"}


# --- §3.1: two rules with one label are one environment in the classifier too ----------


def _seven_zip_features(**high):
    base = {
        "data_descriptor_present": False,
        "local_extra_field_ids": [],
        "central_extra_field_ids": [0x000A],
        "host_os": 0,
        "has_consistent_host_os": True,
    }
    base.update(high)
    return {"summary": {"total_entries": 1}, "high_weight": base}


def test_same_label_rules_matching_algorithm1_give_one_high_candidate():
    twin = replace(RULES_WINDOWS_7ZIP, catalog="observed", notes="twin")
    result = AutomatedClassifier([RULES_WINDOWS_7ZIP, twin]).classify(_seven_zip_features())
    assert [(c.target_os, c.application, c.weight_tier) for c in result] == [
        ("Windows", "7-Zip", "HIGH")
    ]
    assert result[0].confidence == 1.0


def test_same_label_rules_in_algorithm3_are_merged_and_not_ambiguous():
    twin = replace(RULES_WINDOWS_7ZIP, catalog="observed", notes="twin")
    other = replace(
        RULES_WINDOWS_WINRAR,
        data_descriptor_required=False,
        local_extra_ids=(),
        central_extra_ids=(0x000A,),
        extra_5455_length_local=None,
        extra_5455_length_central=None,
    )
    result = AutomatedClassifier([RULES_WINDOWS_7ZIP, twin, other]).classify(_seven_zip_features())
    labels = [(c.target_os, c.application) for c in result]
    assert sorted(labels) == [("Windows", "7-Zip"), ("Windows", "WinRAR")]
    assert all(c.weight_tier == "SUBSIDIARY" for c in result)
