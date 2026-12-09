"""Observed Windows creation profiles, pre-registered for #22 (#42, #43).

Values come from docs/research/eval-002-heldout-preregistration.md §3. Archives are built
byte by byte with ASCII names, the case where the paper's Table 6 profiles of 7-Zip, WinRAR
and Bandizip tie. Expected tools are written by hand from that table, not from the code.
"""

from dataclasses import dataclass, fields, replace
import io
import struct
from typing import List, Optional
import zlib

import pytest

from zip_fingerprint.classifier import AutomatedClassifier
from zip_fingerprint.constants import (
    EXTRA_HEADER_UNICODE_PATH,
    SIG_CENTRAL_DIRECTORY_HEADER,
    SIG_END_OF_CENTRAL_DIRECTORY,
    SIG_LOCAL_FILE_HEADER,
)
from zip_fingerprint.extractor import StructuralFeatureExtractor
from zip_fingerprint.observed_rules import (
    POWERSHELL_APPLICATION,
    ROUND2_PROFILES,
    WINDOWS_CREATION_PROFILES,
    get_observed_catalog,
    get_observed_rules,
)
from zip_fingerprint.parser import ZipBinaryParser
from zip_fingerprint.rules import get_all_rules

FILETIME_BASE = 1610364659 * 10_000_000 + 116444736000000000
NANO_FULL = 1234567  # "fffffff": WinRAR / 7-Zip / Bandizip
NANO_WINZIP = 1230000  # "fff0000": WinZip
NEW_FIELDS = (
    "version_made_by",
    "directory_extract_version",
    "deflate_option_flags",
    "file_external_attributes_zero",
)


def _ntfs(nano: int) -> bytes:
    filetime = FILETIME_BASE + nano
    payload = struct.pack("<IHH", 0, 0x0001, 24) + struct.pack("<QQQ", filetime, filetime, filetime)
    return struct.pack("<HH", 0x000A, len(payload)) + payload


@dataclass
class Tool:
    made_by: int
    directory_extract: Optional[int]  # None: the tool writes no directory entries
    deflate_flags: int = 0
    external: int = 0x20
    nano: Optional[int] = NANO_FULL  # None: no NTFS extra field
    root_folder: bool = True


TOOLS = {
    "7-Zip": Tool(made_by=63, directory_extract=20),
    "WinRAR": Tool(made_by=31, directory_extract=10),
    "Bandizip": Tool(made_by=20, directory_extract=20),
    "WinZip": Tool(made_by=20, directory_extract=10, deflate_flags=0x2, nano=NANO_WINZIP),
    "Compressed folder": Tool(made_by=20, directory_extract=20, nano=None, root_folder=False),
    POWERSHELL_APPLICATION: Tool(made_by=20, directory_extract=None, external=0, nano=None),
}


def build_archive(tool: Tool, made_by_override: Optional[List[int]] = None) -> bytes:
    """``folder`` layout: root/, root/sub/, root/a.txt (deflate), root/sub/b.txt (deflate)."""
    names = ["root/", "root/sub/", "root/a.txt", "root/sub/b.txt"]
    if not tool.root_folder:
        names.remove("root/")
    if tool.directory_extract is None:
        names = [name for name in names if not name.endswith("/")]
    buf = io.BytesIO()
    rows = []
    for index, name in enumerate(names):
        is_dir = name.endswith("/")
        data = b"" if is_dir else f"payload {name}".encode()
        method = 0 if is_dir else 8
        extract = tool.directory_extract if is_dir else 20
        flags = 0 if is_dir else tool.deflate_flags
        external = 0x10 if is_dir else tool.external
        extra = _ntfs(tool.nano) if tool.nano is not None else b""
        made_by = made_by_override[index] if made_by_override else tool.made_by
        raw = name.encode("ascii")
        offset = buf.tell()
        buf.write(
            struct.pack(
                "<IHHHHHIIIHH",
                SIG_LOCAL_FILE_HEADER,
                extract,
                flags,
                method,
                0x5B9F,
                0x522B,
                zlib.crc32(data),
                len(data),
                len(data),
                len(raw),
                0,
            )
        )
        buf.write(raw + data)
        rows.append((raw, data, method, extract, flags, external, extra, made_by, offset))
    cd_offset = buf.tell()
    for raw, data, method, extract, flags, external, extra, made_by, offset in rows:
        buf.write(
            struct.pack(
                "<IHHHHHHIIIHHHHHII",
                SIG_CENTRAL_DIRECTORY_HEADER,
                made_by,
                extract,
                flags,
                method,
                0x5B9F,
                0x522B,
                zlib.crc32(data),
                len(data),
                len(data),
                len(raw),
                len(extra),
                0,
                0,
                0,
                external,
                offset,
            )
        )
        buf.write(raw + extra)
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


def features_of(data: bytes):
    with ZipBinaryParser(data) as parser:
        archive = parser.parse()
    return StructuralFeatureExtractor(archive).extract()


def top(candidates):
    best = max(c.confidence for c in candidates)
    return [(c.target_os, c.application) for c in candidates if c.confidence == best]


# ----------------------------------------------------------------------------- catalogs
def test_paper_rules_leave_new_fields_unset():
    for rule in get_all_rules():
        assert rule.catalog == "paper"
        for name in NEW_FIELDS:
            assert getattr(rule, name) is None, (rule.application, name)


def test_observed_catalog_refines_windows_paper_rules_and_adds_powershell():
    paper = {(r.target_os, r.application): r for r in get_all_rules()}
    # Round-2 profiles (#74) sit next to a same-label rule: see test_observed_round2_profiles.
    round2 = [p.rule for p in ROUND2_PROFILES]
    catalog = [r for r in get_observed_catalog() if not any(r is q for q in round2)]
    by_env = {}
    for rule in catalog:
        assert (rule.target_os, rule.application) not in by_env, "duplicate environment"
        by_env[(rule.target_os, rule.application)] = rule

    for env, rule in paper.items():
        refined = by_env[env]
        if env[0] == "Windows":
            assert refined.catalog == "observed"
            # unscored_subsidiary (amendment 2.1) only drops Algorithm 3 signals; checked apart.
            reset = replace(
                refined,
                catalog="paper",
                notes=rule.notes,
                unscored_subsidiary=(),
                **dict.fromkeys(NEW_FIELDS),
            )
            assert reset == rule, f"HIGH/paper criteria changed for {env}"
        else:
            assert refined is rule
    assert ("Windows", POWERSHELL_APPLICATION) in by_env
    # Only the six pre-registered creation profiles; #35 modification layouts stay out.
    for rule in get_observed_rules():
        assert (rule.target_os, rule.application) not in by_env
    assert len(catalog) == len(paper) + 1


def test_preregistered_profile_values():
    expected = {
        "7-Zip": (63, 20, 0, False),
        "WinRAR": (31, 10, 0, False),
        "Bandizip": (20, 20, 0, False),
        "WinZip": (20, 10, 2, False),
        "Compressed folder": (20, 20, 0, False),
        POWERSHELL_APPLICATION: (20, 20, 0, True),
    }
    profiles = {p.rule.application: p for p in WINDOWS_CREATION_PROFILES}
    assert set(profiles) == set(expected)
    for application, values in expected.items():
        rule = profiles[application].rule
        assert tuple(getattr(rule, name) for name in NEW_FIELDS) == values
        assert (
            profiles[application]
            .source["preregistration"]
            .endswith("eval-002-heldout-preregistration.md")
        )


def test_powershell_profile_high_criteria():
    rule = next(
        p.rule for p in WINDOWS_CREATION_PROFILES if p.rule.application == POWERSHELL_APPLICATION
    )
    assert rule.target_os == "Windows"
    assert rule.host_os_code == 0
    assert rule.data_descriptor_required is False
    assert rule.local_extra_ids == rule.central_extra_ids == ()
    assert rule.local_extra_ids_unicode == rule.central_extra_ids_unicode == ()


# ----------------------------------------------------------------------------- features
def test_extractor_reports_header_fields_outside_hashed_features():
    features = features_of(build_archive(TOOLS["WinZip"]))
    assert features["header_fields"] == {
        "version_made_by": 20,
        "directory_extract_version": 10,
        "deflate_option_flags": 2,
        "file_external_attributes_zero": False,
    }
    for section in ("high_weight", "subsidiary", "summary"):
        assert not set(NEW_FIELDS) & set(features[section])


def test_header_fields_mixed_and_missing_values():
    mixed = features_of(build_archive(TOOLS["7-Zip"], made_by_override=[63, 63, 20, 63]))
    assert mixed["header_fields"]["version_made_by"] == "mixed"
    no_dirs = features_of(build_archive(TOOLS[POWERSHELL_APPLICATION]))
    assert no_dirs["header_fields"]["directory_extract_version"] is None
    assert no_dirs["header_fields"]["file_external_attributes_zero"] is True


# ----------------------------------------------------------------------------- classification
@pytest.mark.parametrize("application", sorted(TOOLS))
def test_observed_catalog_names_the_creating_tool(application):
    features = features_of(build_archive(TOOLS[application]))
    candidates = AutomatedClassifier(rules=get_observed_catalog()).classify(features)
    assert top(candidates) == [("Windows", application)]


@pytest.mark.parametrize("application", ["7-Zip", "WinRAR", "Bandizip"])
def test_paper_catalog_still_ties_without_new_fields(application):
    features = features_of(build_archive(TOOLS[application]))
    tied = top(AutomatedClassifier().classify(features))
    assert {("Windows", "7-Zip"), ("Windows", "WinRAR"), ("Windows", "Bandizip")} <= set(tied)


@pytest.mark.parametrize("application", sorted(TOOLS))
def test_default_classifier_ignores_header_fields(application):
    features = features_of(build_archive(TOOLS[application]))
    without = {key: value for key, value in features.items() if key != "header_fields"}
    assert AutomatedClassifier().classify(features) == AutomatedClassifier().classify(without)


def test_mixed_version_made_by_counts_against_every_profile():
    features = features_of(build_archive(TOOLS["7-Zip"], made_by_override=[63, 63, 20, 63]))
    candidates = AutomatedClassifier(rules=get_observed_catalog()).classify(features)
    seven = next(c for c in candidates if c.application == "7-Zip")
    assert any(note.startswith("Conflicting version_made_by") for note in seven.notes)


def test_new_fields_are_dataclass_fields_with_none_default():
    defaults = {f.name: f.default for f in fields(get_all_rules()[0].__class__)}
    for name in NEW_FIELDS:
        assert defaults[name] is None
    assert defaults["catalog"] == "paper"


# ------------------------------------------------------------- amendment 2.1 (WinRAR, #44)
VERSION_DEPENDENT = ("unicode_extra_field_variant", "double_zipping")


def winrar_623_auxiliary(with_unicode_path: bool = False):
    """WinRAR 6.23 `auxiliary` layout: NFC names without 0x7075, nested ZIP recompressed."""
    features = features_of(build_archive(TOOLS["WinRAR"]))
    features["subsidiary"]["unicode_normalization"] = "NFC"
    features["subsidiary"]["double_zipping"] = "RECOMPRESSED"
    if with_unicode_path:  # the author's WinRAR sample also writes 0x7075
        for key in ("local_extra_field_ids", "central_extra_field_ids"):
            features["high_weight"][key] = sorted(
                set(features["high_weight"][key]) | {EXTRA_HEADER_UNICODE_PATH}
            )
        features["high_weight"]["central_extra_field_sequence"] = [0x000A, 0x7075]
        features["subsidiary"]["double_zipping"] = None
    return features


def test_only_the_observed_winrar_profile_leaves_signals_unscored():
    for rule in get_all_rules():
        assert rule.unscored_subsidiary == ()
    for rule in get_observed_catalog():
        expected = (
            VERSION_DEPENDENT
            if (rule.catalog, rule.application)
            == (
                "observed",
                "WinRAR",
            )
            else ()
        )
        assert rule.unscored_subsidiary == expected, rule.application


def test_observed_winrar_wins_without_0x7075_and_with_recompressed_nested_zip():
    features = winrar_623_auxiliary()
    observed = AutomatedClassifier(rules=get_observed_catalog()).classify(features)
    assert top(observed) == [("Windows", "WinRAR")]
    winrar = next(c for c in observed if c.application == "WinRAR")
    assert not any(name in note for note in winrar.notes for name in VERSION_DEPENDENT)
    # The paper catalog keeps the reproduction finding: still not a unique WinRAR answer.
    paper = AutomatedClassifier().classify(features)
    assert top(paper) != [("Windows", "WinRAR")]


def test_observed_winrar_still_matches_an_archive_with_0x7075():
    observed = AutomatedClassifier(rules=get_observed_catalog()).classify(
        winrar_623_auxiliary(with_unicode_path=True)
    )
    assert top(observed) == [("Windows", "WinRAR")]


def test_unscored_names_are_real_subsidiary_signals():
    rule = next(r for r in get_observed_catalog() if r.application == "WinRAR")
    features = winrar_623_auxiliary()
    names = {
        name
        for name, *_ in AutomatedClassifier._subsidiary_evidence(
            features, replace(rule, unscored_subsidiary=())
        )
    }
    assert set(VERSION_DEPENDENT) <= names
