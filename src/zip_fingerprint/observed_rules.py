"""Fingerprint profiles observed in this project's own native experiments.

These profiles are **not** data from Um et al. (2021): ``rules.py`` keeps the paper's
Tables 6 and 7 verbatim. Each profile here records the run and evidence it was measured
from. They are used only when a caller asks for them; default classification and tracking
ignore them.

Two groups:

- ``OBSERVED_PROFILES`` (``get_observed_rules()``): layouts the paper has no profile for,
  used by ``provenance --observed-profiles`` (issue #35,
  docs/evaluation/sw2-screening-2026-11-26.md).
- ``WINDOWS_CREATION_PROFILES``: the paper's Windows profiles refined with header fields
  outside Table 6, plus PowerShell ``Compress-Archive``. Frozen in the pre-registration
  docs/research/eval-002-heldout-preregistration.md (issues #42, #43) before any held-out
  sample existed. ``get_observed_catalog()`` is the "paper + observed" catalog of #22.
"""

from dataclasses import dataclass, replace
from typing import Dict, List, Tuple

from zip_fingerprint.constants import (
    EXTRA_HEADER_EXTENDED_TS,
    EXTRA_HEADER_UNICODE_PATH,
    EXTRA_HEADER_UNIX_UID_GID,
    HostOS,
)
from zip_fingerprint.rules import (
    CATALOG_OBSERVED,
    CATALOG_PAPER,
    RULES_TABLE_WINDOWS,
    FingerprintRule,
    get_all_rules,
)

__all__ = [
    "CATALOG_OBSERVED",
    "CATALOG_PAPER",
    "ObservedProfile",
    "BANDIZIP_REWRITE",
    "OBSERVED_PROFILES",
    "POWERSHELL_APPLICATION",
    "ROUND2_PROFILES",
    "WINDOWS_CREATION_PROFILES",
    "get_observed_rules",
    "get_observed_catalog",
    "catalog_of",
]


@dataclass(frozen=True)
class ObservedProfile:
    """A rule measured natively, with the provenance of the measurement."""

    rule: FingerprintRule
    source: Dict[str, str]


# Bandizip 7.47.0.1 deleting an entry from a 7-Zip 26.04 archive rewrites every survivor:
# the 0x000A NTFS block is dropped and only 0x7075 remains, for non-ASCII names. This
# layout differs from an archive Bandizip creates (paper profile: CDH 0x000A [+ 0x7075]).
BANDIZIP_REWRITE = ObservedProfile(
    rule=FingerprintRule(
        target_os="Windows",
        application="Bandizip 7.47 (rewrite, observed)",
        host_os_code=HostOS.MSDOS_WINDOWS,
        data_descriptor_required=False,
        local_extra_ids=(),
        central_extra_ids=(),
        local_extra_ids_unicode=(EXTRA_HEADER_UNICODE_PATH,),
        central_extra_ids_unicode=(EXTRA_HEADER_UNICODE_PATH,),
        notes="Observed natively; not part of Um et al. (2021).",
        catalog=CATALOG_OBSERVED,
    ),
    source={
        "run": "run-sw2-_kiollnq",
        "confirmation_run": "run-sw2-gtjtd6ue",
        "cell": "S6",
        "sw1": "7-Zip 26.04",
        "sw2": "Bandizip 7.47.0.1 (portable)",
        "operation": "delete target.txt",
        "date": "2026-11-26",
        "after_sha256": "fefce78ded371e07ba2d5e9b6e01349a6a5a57f00199edf788a098ee8a55e113",
        "evidence": (
            "https://github.com/HuynhHHuy/zip-fingerprinting/releases/tag/"
            "evidence-ph4-prov-002-sw2-2026-11-26"
        ),
    },
)

OBSERVED_PROFILES: Tuple[ObservedProfile, ...] = (BANDIZIP_REWRITE,)

# --------------------------------------------------------------------------- #22 / #43
PREREGISTRATION = "docs/research/eval-002-heldout-preregistration.md"
# Same application name the ground-truth generator records for this tool.
POWERSHELL_APPLICATION = "PowerShell Compress-Archive"

_DEVELOPMENT_SET = (
    "run-xzp9n65j, run-49gonnjf, run-xvkrpl03 (evidence-ph7-eval-002-2026-11-25) "
    "and author samples set1-set4 (#17)"
)


def _refine(
    application: str,
    version_made_by: int,
    directory_extract_version: int,
    deflate_option_flags: int,
    measured_on: str,
    unscored_subsidiary: Tuple[str, ...] = (),
) -> ObservedProfile:
    paper = RULES_TABLE_WINDOWS[application]
    rule = replace(
        paper,
        version_made_by=version_made_by,
        directory_extract_version=directory_extract_version,
        deflate_option_flags=deflate_option_flags,
        file_external_attributes_zero=False,
        catalog=CATALOG_OBSERVED,
        unscored_subsidiary=unscored_subsidiary,
        notes=(
            f"{paper.notes} | Observed header fields (not Um et al. 2021), "
            f"see {PREREGISTRATION}."
        ),
    )
    return ObservedProfile(
        rule=rule,
        source={"preregistration": PREREGISTRATION, "measured_on": measured_on},
    )


WINDOWS_CREATION_PROFILES: Tuple[ObservedProfile, ...] = (
    _refine("7-Zip", 63, 20, 0, _DEVELOPMENT_SET),
    # Amendment 2.1: WinRAR 6.23 writes no 0x7075 for Unicode names and recompresses a
    # nested ZIP, while the author's WinRAR sample writes 0x7075 (Table 6). Both signals are
    # version-dependent, so this profile scores neither.
    _refine(
        "WinRAR",
        31,
        10,
        0,
        _DEVELOPMENT_SET,
        unscored_subsidiary=("unicode_extra_field_variant", "double_zipping"),
    ),
    _refine("Bandizip", 20, 20, 0, "author samples set1-set2 (#17)"),
    _refine("WinZip", 20, 10, 2, "author samples set1-set2 (#17)"),
    _refine("Compressed folder", 20, 20, 0, "author samples set1-set2 (#17)"),
    ObservedProfile(
        rule=FingerprintRule(
            target_os="Windows",
            application=POWERSHELL_APPLICATION,
            host_os_code=HostOS.MSDOS_WINDOWS,
            data_descriptor_required=False,
            local_extra_ids=(),
            central_extra_ids=(),
            version_made_by=20,
            directory_extract_version=20,
            deflate_option_flags=0,
            file_external_attributes_zero=True,
            notes=(
                ".NET ZipArchive via Compress-Archive: no extra fields, file attributes 0; "
                "Archive module 1.2.7 writes empty folders only, 1.0.1.0 no folders. "
                f"Observed, not Um et al. (2021), see {PREREGISTRATION}."
            ),
            catalog=CATALOG_OBSERVED,
        ),
        source={
            "preregistration": PREREGISTRATION,
            "measured_on": "run-xzp9n65j, run-49gonnjf, run-xvkrpl03",
        },
    ),
)


# --------------------------------------------------------------------------- #22 round 2 / #74
PREREGISTRATION_ROUND2 = "docs/research/eval-002-round2-preregistration.md"

# P1: Windows 11 10.0.26200 "Send to -> Compressed (zipped) folder". Unix host byte, data
# descriptors, 0x7875 before 0x5455, central 0x5455 carries only the mtime (5 bytes),
# uid/gid 0/0. Distinct from GNOME Files (0x5455 first, 13/13 bytes, uid/gid 1000).
SEND_TO_WIN11 = ObservedProfile(
    rule=FingerprintRule(
        target_os="Windows",
        application="Compressed folder",
        host_os_code=HostOS.UNIX_LINUX,
        data_descriptor_required=True,
        local_extra_ids=(EXTRA_HEADER_UNIX_UID_GID, EXTRA_HEADER_EXTENDED_TS),
        central_extra_ids=(EXTRA_HEADER_UNIX_UID_GID, EXTRA_HEADER_EXTENDED_TS),
        central_extra_sequence=(EXTRA_HEADER_UNIX_UID_GID, EXTRA_HEADER_EXTENDED_TS),
        extra_5455_length_local=13,
        extra_5455_length_central=5,
        default_uid_gid=(0, 0),
        double_zipping_behavior=True,
        version_made_by=788,
        directory_extract_version=20,
        deflate_option_flags=0,
        file_external_attributes_zero=False,
        notes=(
            "Windows 11 'Send to -> Compressed (zipped) folder' (10.0.26200): Unix host byte, "
            "data descriptors, 0x7875 then 0x5455 (central 5 bytes), uid/gid 0. "
            f"Observed, not Um et al. (2021), see {PREREGISTRATION_ROUND2}."
        ),
        catalog=CATALOG_OBSERVED,
    ),
    source={
        "preregistration": PREREGISTRATION_ROUND2,
        "measured_on": "run-b5b3g5vc, run-o_3kdl79 (evidence-ph7-eval-002-heldout-2026-11-30)",
    },
)

# P2: Bandizip 6.29.0.1 bc.exe on Windows 10 v2004: no 0x000A, 0x7075 only for non-ASCII
# names; otherwise as Bandizip (root folder entry, nested ZIP recompressed).
BANDIZIP_629 = ObservedProfile(
    rule=FingerprintRule(
        target_os="Windows",
        application="Bandizip",
        host_os_code=HostOS.MSDOS_WINDOWS,
        data_descriptor_required=False,
        local_extra_ids=(),
        central_extra_ids=(),
        local_extra_ids_unicode=(EXTRA_HEADER_UNICODE_PATH,),
        central_extra_ids_unicode=(EXTRA_HEADER_UNICODE_PATH,),
        central_extra_sequence=(EXTRA_HEADER_UNICODE_PATH,),
        unicode_normalization="NFC",
        double_zipping_behavior=True,
        root_folder_header_exists=True,
        version_made_by=20,
        directory_extract_version=20,
        deflate_option_flags=0,
        file_external_attributes_zero=False,
        notes=(
            "Bandizip 6.29 bc.exe: no 0x000A NTFS block, 0x7075 only for non-ASCII names. "
            f"Observed, not Um et al. (2021), see {PREREGISTRATION_ROUND2}."
        ),
        catalog=CATALOG_OBSERVED,
    ),
    source={
        "preregistration": PREREGISTRATION_ROUND2,
        "measured_on": "run-6o6mv6dp (evidence-ph7-eval-002-heldout-2026-11-30)",
    },
)

ROUND2_PROFILES: Tuple[ObservedProfile, ...] = (SEND_TO_WIN11, BANDIZIP_629)


def get_observed_rules() -> List[FingerprintRule]:
    """Return the layouts the paper has no profile for (used by ``provenance``)."""
    return [profile.rule for profile in OBSERVED_PROFILES]


def get_observed_catalog() -> List[FingerprintRule]:
    """Return the "paper + observed" catalog of #22.

    Each Windows paper rule is replaced by its refined copy, which keeps every paper
    criterion and adds the observed header fields; the other paper rules are unchanged.
    PowerShell is appended. Exactly the six profiles of the pre-registration (section 3.2)
    are added: the ``OBSERVED_PROFILES`` modification layouts are not creation profiles.

    Round 2 (#74) adds the two profiles of ``ROUND2_PROFILES`` next to the round-1 profile
    with the same label; they replace nothing.
    """
    refined = {(p.rule.target_os, p.rule.application): p.rule for p in WINDOWS_CREATION_PROFILES}
    catalog = [refined.pop((r.target_os, r.application), r) for r in get_all_rules()]
    return catalog + list(refined.values()) + [p.rule for p in ROUND2_PROFILES]


def catalog_of(environment: Tuple[str, str]) -> str:
    """Name the catalog of an ``OBSERVED_PROFILES`` environment: ``"observed"`` or ``"paper"``.

    Refined Windows profiles share their paper rule's name, so use ``rule.catalog`` for them.
    """
    observed = {(rule.target_os, rule.application) for rule in get_observed_rules()}
    return CATALOG_OBSERVED if tuple(environment) in observed else CATALOG_PAPER
