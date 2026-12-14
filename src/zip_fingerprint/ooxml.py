"""OOXML (OPC) structural and semantic feature extraction (#49) and classification (#50)."""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union
import xml.etree.ElementTree as ET
import zipfile
import zlib

from zip_fingerprint.extractor import dos_to_datetime
from zip_fingerprint.models import ZipArchiveRecord
from zip_fingerprint.parser import ZipBinaryParser

MAX_XML_BYTES = 1_048_576
DOS_EPOCH_1980_DATE = 0x0021
_DOCPROPS_APP = "docprops/app.xml"
_CONTENT_TYPES = "[content_types].xml"
_DOCPROPS_PREFIX = "docprops/"

# SHA-256 of docx/templates/default-docx-template/docProps/app.xml shipped by python-docx
# (identical in 0.8.11 and 1.2.0). python-docx copies this file unchanged into every document
# created from its default template; it claims "Microsoft Macintosh Word".
# Source: docs/research/ooxml-072-preregistration.md section 1 (#72).
PYTHON_DOCX_DEFAULT_APP_XML_SHA256 = (
    "be664981c3141cddfc59362beb287ebf20d0773660e2dd6faac5968a5930a081"
)
_PYTHON_LABEL = "python-docx/openpyxl"


@dataclass(frozen=True)
class OOXMLSemanticMetadata:
    """Semantic metadata extracted from docProps/app.xml (mutable, cross-check only)."""

    application: Optional[str] = None
    app_version: Optional[str] = None
    source_member: Optional[str] = None
    mutable: bool = True
    note: str = (
        "Mutable semantic metadata (docProps/app.xml); "
        "cross-check against structural ZIP features only."
    )
    parse_error: Optional[str] = None
    sha256: Optional[str] = None


@dataclass(frozen=True)
class OOXMLFeatureVector:
    """Deterministic feature vector describing an OOXML OPC ZIP package."""

    file_path: str
    is_opc_package: bool
    document_type: str
    entry_count: int
    entry_order: Tuple[str, ...]
    entry_group_order: Tuple[str, ...]
    content_types_index: Optional[int]
    content_types_first: bool
    has_data_descriptor: bool
    data_descriptor_count: int
    lfh_extra_field_ids: Tuple[int, ...]
    cdh_extra_field_ids: Tuple[int, ...]
    version_made_by_values: Tuple[int, ...]
    extract_version_values: Tuple[int, ...]
    compression_methods: Tuple[int, ...]
    deflate_gp_flags: Tuple[int, ...]
    timestamps_identical: bool
    timestamp_dispersion_seconds: Optional[int]
    has_dos_epoch_1980: bool
    all_dos_epoch_1980: bool
    semantic_metadata: OOXMLSemanticMetadata
    has_docprops_part: bool = False

    def to_dict(self) -> Dict[str, Any]:
        """Convert feature vector into a deterministic JSON-serializable dict."""
        return {
            "file_path": self.file_path,
            "is_opc_package": self.is_opc_package,
            "document_type": self.document_type,
            "entry_count": self.entry_count,
            "entry_order": list(self.entry_order),
            "entry_group_order": list(self.entry_group_order),
            "content_types_index": self.content_types_index,
            "content_types_first": self.content_types_first,
            "has_data_descriptor": self.has_data_descriptor,
            "data_descriptor_count": self.data_descriptor_count,
            "lfh_extra_field_ids": list(self.lfh_extra_field_ids),
            "cdh_extra_field_ids": list(self.cdh_extra_field_ids),
            "version_made_by_values": list(self.version_made_by_values),
            "extract_version_values": list(self.extract_version_values),
            "compression_methods": list(self.compression_methods),
            "deflate_gp_flags": list(self.deflate_gp_flags),
            "timestamps_identical": self.timestamps_identical,
            "timestamp_dispersion_seconds": self.timestamp_dispersion_seconds,
            "has_dos_epoch_1980": self.has_dos_epoch_1980,
            "all_dos_epoch_1980": self.all_dos_epoch_1980,
            "has_docprops_part": self.has_docprops_part,
            "semantic_metadata": {
                "application": self.semantic_metadata.application,
                "app_version": self.semantic_metadata.app_version,
                "source_member": self.semantic_metadata.source_member,
                "mutable": self.semantic_metadata.mutable,
                "note": self.semantic_metadata.note,
                "parse_error": self.semantic_metadata.parse_error,
                "sha256": self.semantic_metadata.sha256,
            },
        }


def _normalize_member(name: str) -> str:
    return name.replace("\\", "/").lstrip("/")


def _detect_document_type(is_opc: bool, entry_names: Tuple[str, ...]) -> str:
    if not is_opc:
        return "unknown"
    prefixes = {_normalize_member(n).split("/", 1)[0].lower() for n in entry_names if "/" in n}
    for doc_type in ("word", "xl", "ppt"):
        if doc_type in prefixes:
            return doc_type
    return "unknown"


def _extract_group_order(entry_names: Tuple[str, ...]) -> Tuple[str, ...]:
    seen: List[str] = []
    seen_set = set()
    for name in entry_names:
        norm = _normalize_member(name)
        group = norm.split("/", 1)[0] if norm else ""
        if group and group not in seen_set:
            seen_set.add(group)
            seen.append(group)
    return tuple(seen)


def _read_app_xml_safely(archive_path: Path) -> OOXMLSemanticMetadata:
    if not archive_path.is_file():
        return OOXMLSemanticMetadata()

    try:
        with zipfile.ZipFile(archive_path, "r") as zf:
            target_info = None
            for info in zf.infolist():
                if _normalize_member(info.filename).lower() == _DOCPROPS_APP:
                    target_info = info
                    break
            if target_info is None:
                return OOXMLSemanticMetadata()
            if target_info.file_size > MAX_XML_BYTES:
                return OOXMLSemanticMetadata(
                    source_member=target_info.filename,
                    parse_error=(
                        f"XML member size {target_info.file_size} exceeds {MAX_XML_BYTES} bytes."
                    ),
                )
            raw = zf.read(target_info.filename)
            if len(raw) > MAX_XML_BYTES:
                return OOXMLSemanticMetadata(
                    source_member=target_info.filename,
                    parse_error=f"XML payload {len(raw)} exceeds {MAX_XML_BYTES} bytes.",
                )
            lower_raw = raw.lower()
            if b"<!doctype" in lower_raw or b"<!entity" in lower_raw:
                return OOXMLSemanticMetadata(
                    source_member=target_info.filename,
                    parse_error="Disallowed DTD/ENTITY declaration in XML.",
                )
            raw_sha256 = hashlib.sha256(raw).hexdigest()
            root = ET.fromstring(raw)
    # zipfile also raises zlib.error (bad deflate), RuntimeError (encrypted member),
    # NotImplementedError (unsupported method/version) and EOFError (truncated data).
    except (
        OSError,
        zipfile.BadZipFile,
        ET.ParseError,
        zlib.error,
        RuntimeError,
        NotImplementedError,
        EOFError,
    ) as exc:
        return OOXMLSemanticMetadata(parse_error=str(exc) or type(exc).__name__)

    application: Optional[str] = None
    app_version: Optional[str] = None
    for elem in root.iter():
        local = elem.tag.rsplit("}", 1)[-1]
        text = elem.text.strip() if elem.text else None
        if local == "Application" and text:
            application = text
        elif local == "AppVersion" and text:
            app_version = text
    return OOXMLSemanticMetadata(
        application=application,
        app_version=app_version,
        source_member=target_info.filename,
        sha256=raw_sha256,
    )


class OOXMLFeatureExtractor:
    """Extract structural and semantic features from an OOXML package."""

    def __init__(self, source: Union[str, Path, ZipArchiveRecord]) -> None:
        self._source = source

    def extract(self) -> OOXMLFeatureVector:
        """Parse archive if needed and return deterministic OOXMLFeatureVector."""
        if isinstance(self._source, ZipArchiveRecord):
            record = self._source
        else:
            with ZipBinaryParser(self._source) as parser:
                record = parser.parse()

        cdhs = record.central_directory_headers
        lfhs = record.local_file_headers
        headers = cdhs if cdhs else lfhs

        entry_order = tuple(h.file_name for h in headers)
        content_types_index: Optional[int] = None
        for idx, name in enumerate(entry_order):
            if _normalize_member(name).lower() == _CONTENT_TYPES:
                content_types_index = idx
                break

        is_opc = content_types_index is not None
        document_type = _detect_document_type(is_opc, entry_order)
        entry_group_order = _extract_group_order(entry_order)

        data_descriptor_count = sum(1 for lfh in lfhs if lfh.has_data_descriptor)
        has_data_descriptor = data_descriptor_count > 0

        lfh_extra_ids = tuple(sorted({ef.header_id for lfh in lfhs for ef in lfh.extra_fields}))
        cdh_extra_ids = tuple(sorted({ef.header_id for cdh in cdhs for ef in cdh.extra_fields}))
        version_made_by = tuple(sorted({cdh.version_made_by for cdh in cdhs}))
        extract_versions = tuple(sorted({cdh.extract_version for cdh in cdhs}))
        compression_methods = tuple(sorted({cdh.compression_method for cdh in cdhs}))
        deflate_gp_flags = tuple(
            sorted({cdh.gp_bit_flag & 0x0006 for cdh in cdhs if cdh.compression_method == 8})
        )

        raw_times = [(h.last_mod_time, h.last_mod_date) for h in headers]
        timestamps_identical = bool(raw_times) and len(set(raw_times)) == 1
        decoded_times = [dt for t, d in raw_times if (dt := dos_to_datetime(t, d)) is not None]
        dispersion: Optional[int]
        if not decoded_times:
            dispersion = None
        else:
            dispersion = int((max(decoded_times) - min(decoded_times)).total_seconds())

        has_epoch_1980 = any(d == DOS_EPOCH_1980_DATE for _, d in raw_times)
        all_epoch_1980 = bool(raw_times) and all(d == DOS_EPOCH_1980_DATE for _, d in raw_times)

        semantic = _read_app_xml_safely(Path(record.file_path))
        has_docprops_part = any(
            _normalize_member(name).lower().startswith(_DOCPROPS_PREFIX) for name in entry_order
        )

        return OOXMLFeatureVector(
            file_path=record.file_path,
            is_opc_package=is_opc,
            document_type=document_type,
            entry_count=len(entry_order),
            entry_order=entry_order,
            entry_group_order=entry_group_order,
            content_types_index=content_types_index,
            content_types_first=content_types_index == 0,
            has_data_descriptor=has_data_descriptor,
            data_descriptor_count=data_descriptor_count,
            lfh_extra_field_ids=lfh_extra_ids,
            cdh_extra_field_ids=cdh_extra_ids,
            version_made_by_values=version_made_by,
            extract_version_values=extract_versions,
            compression_methods=compression_methods,
            deflate_gp_flags=deflate_gp_flags,
            timestamps_identical=timestamps_identical,
            timestamp_dispersion_seconds=dispersion,
            has_dos_epoch_1980=has_epoch_1980,
            all_dos_epoch_1980=all_epoch_1980,
            semantic_metadata=semantic,
            has_docprops_part=has_docprops_part,
        )


@dataclass(frozen=True)
class OOXMLRule:
    """Heuristic structural rule for identifying OOXML authoring software (#50)."""

    software: str
    source: str
    has_data_descriptor: Optional[bool] = None
    content_types_first: Optional[bool] = None
    all_dos_epoch_1980: Optional[bool] = None
    timestamps_identical: Optional[bool] = None
    expected_lfh_extra_ids: Optional[Tuple[int, ...]] = None
    expected_deflate_gp_flags: Optional[Tuple[int, ...]] = None
    expected_version_made_by: Optional[Tuple[int, ...]] = None
    expected_compression_methods: Optional[Tuple[int, ...]] = None
    has_docprops_part: Optional[bool] = None


@dataclass(frozen=True)
class OOXMLCandidate:
    """Single scored software candidate from OOXMLClassifier."""

    software: str
    score: float
    matched_signals: Tuple[str, ...]
    mismatched_signals: Tuple[str, ...]
    rule_source: str


@dataclass(frozen=True)
class OOXMLClassificationResult:
    """Deterministic classification result for an OOXML package."""

    status: str  # "classified", "ambiguous", "unknown", "not_opc"
    predicted_software: Optional[str]
    candidates: Tuple[OOXMLCandidate, ...]
    features: OOXMLFeatureVector
    score_note: str = "Heuristic rule score (0.0-1.0); not a calibrated probability."

    def to_dict(self) -> Dict[str, Any]:
        """Serialize classification result to a deterministic JSON-compatible dict."""
        return {
            "status": self.status,
            "predicted_software": self.predicted_software,
            "score_note": self.score_note,
            "candidates": [
                {
                    "software": c.software,
                    "score": c.score,
                    "matched_signals": list(c.matched_signals),
                    "mismatched_signals": list(c.mismatched_signals),
                    "rule_source": c.rule_source,
                }
                for c in self.candidates
            ],
            "features": self.features.to_dict(),
        }


_PREREG = "docs/research/ooxml-050-preregistration.md"
_DEV_NATIVE = "evidence-ph8-ooxml-2026-12-01"
_DEV_LIBREOFFICE = "evidence-ph8-ooxml-libreoffice-2026-12-03"
_DEV_MANUAL = "evidence-ph8-ooxml-manual-2026-12-08"
_MS_GROWTH_HINT_EXTRA_ID = 0xA220

# Rules observed on the #50 development set (40 samples, see the preregistration §2-§3).
# Each constraint was constant across every development sample of the software family.
DEFAULT_OOXML_RULES: Tuple[OOXMLRule, ...] = (
    OOXMLRule(
        software="Microsoft Office",
        source=f"observed:run-89a3e12c MS Word/Excel 16.0 ({_DEV_NATIVE}); {_PREREG} §3",
        has_data_descriptor=False,
        content_types_first=True,
        all_dos_epoch_1980=True,
        expected_version_made_by=(45,),
        expected_deflate_gp_flags=(6,),
        expected_lfh_extra_ids=(_MS_GROWTH_HINT_EXTRA_ID,),
    ),
    OOXMLRule(
        software="python-docx/openpyxl",
        source=(
            f"observed:run-97809178 python-docx 1.2.0, openpyxl 3.1.5 ({_DEV_NATIVE}); "
            f"{_PREREG} §3"
        ),
        has_data_descriptor=False,
        all_dos_epoch_1980=False,
        expected_version_made_by=(20,),
        expected_compression_methods=(8,),
        expected_deflate_gp_flags=(0,),
        expected_lfh_extra_ids=(),
    ),
    OOXMLRule(
        software="WPS Office",
        source=f"observed:manual WPS Office 12.1.0.29681 ({_DEV_MANUAL}); {_PREREG} §3",
        has_data_descriptor=False,
        content_types_first=True,
        all_dos_epoch_1980=False,
        expected_version_made_by=(20,),
        expected_compression_methods=(0, 8),
        expected_deflate_gp_flags=(0,),
        expected_lfh_extra_ids=(),
    ),
    OOXMLRule(
        software="LibreOffice",
        source=f"observed:run-ae83de30 LibreOffice 26.8.3.1 ({_DEV_LIBREOFFICE}); {_PREREG} §3",
        has_data_descriptor=True,
        content_types_first=False,
        all_dos_epoch_1980=False,
        expected_version_made_by=(20,),
        expected_compression_methods=(8,),
        expected_deflate_gp_flags=(0,),
        expected_lfh_extra_ids=(),
        has_docprops_part=True,
    ),
    OOXMLRule(
        software="Google Docs/Sheets",
        source=f"observed:manual Google Docs/Sheets web 2026-12-08 ({_DEV_MANUAL}); {_PREREG} §3",
        has_data_descriptor=True,
        content_types_first=False,
        all_dos_epoch_1980=False,
        expected_version_made_by=(20,),
        expected_compression_methods=(8,),
        expected_deflate_gp_flags=(0,),
        expected_lfh_extra_ids=(),
        has_docprops_part=False,
    ),
)


class OOXMLClassifier:
    """Rule-based OOXML software classifier keeping ties as ambiguous (#50)."""

    def __init__(
        self,
        rules: Tuple[OOXMLRule, ...] = DEFAULT_OOXML_RULES,
        min_score: float = 0.5,
    ) -> None:
        self._rules = rules
        self._min_score = min_score

    def _score_rule(self, rule: OOXMLRule, features: OOXMLFeatureVector) -> OOXMLCandidate:
        matched: List[str] = []
        mismatched: List[str] = []

        checks: List[Tuple[str, bool]] = []
        if rule.has_data_descriptor is not None:
            checks.append(
                (
                    f"has_data_descriptor={rule.has_data_descriptor}",
                    features.has_data_descriptor == rule.has_data_descriptor,
                )
            )
        if rule.content_types_first is not None:
            checks.append(
                (
                    f"content_types_first={rule.content_types_first}",
                    features.content_types_first == rule.content_types_first,
                )
            )
        if rule.all_dos_epoch_1980 is not None:
            checks.append(
                (
                    f"all_dos_epoch_1980={rule.all_dos_epoch_1980}",
                    features.all_dos_epoch_1980 == rule.all_dos_epoch_1980,
                )
            )
        if rule.timestamps_identical is not None:
            checks.append(
                (
                    f"timestamps_identical={rule.timestamps_identical}",
                    features.timestamps_identical == rule.timestamps_identical,
                )
            )
        if rule.expected_lfh_extra_ids is not None:
            checks.append(
                (
                    f"lfh_extra_field_ids={list(rule.expected_lfh_extra_ids)}",
                    features.lfh_extra_field_ids == rule.expected_lfh_extra_ids,
                )
            )
        if rule.expected_deflate_gp_flags is not None:
            checks.append(
                (
                    f"deflate_gp_flags={list(rule.expected_deflate_gp_flags)}",
                    features.deflate_gp_flags == rule.expected_deflate_gp_flags,
                )
            )

        if rule.expected_version_made_by is not None:
            checks.append(
                (
                    f"version_made_by_values={list(rule.expected_version_made_by)}",
                    features.version_made_by_values == rule.expected_version_made_by,
                )
            )
        if rule.expected_compression_methods is not None:
            checks.append(
                (
                    f"compression_methods={list(rule.expected_compression_methods)}",
                    features.compression_methods == rule.expected_compression_methods,
                )
            )
        if rule.has_docprops_part is not None:
            checks.append(
                (
                    f"has_docprops_part={rule.has_docprops_part}",
                    features.has_docprops_part == rule.has_docprops_part,
                )
            )

        for label, ok in checks:
            if ok:
                matched.append(label)
            else:
                mismatched.append(label)

        score = round(len(matched) / len(checks), 4) if checks else 0.0
        return OOXMLCandidate(
            software=rule.software,
            score=score,
            matched_signals=tuple(matched),
            mismatched_signals=tuple(mismatched),
            rule_source=rule.source,
        )

    def classify(self, features: OOXMLFeatureVector) -> OOXMLClassificationResult:
        """Classify an OOXMLFeatureVector; ties remain ambiguous."""
        if not features.is_opc_package:
            return OOXMLClassificationResult(
                status="not_opc",
                predicted_software=None,
                candidates=(),
                features=features,
            )

        scored = [self._score_rule(rule, features) for rule in self._rules]
        scored.sort(key=lambda c: (-c.score, c.software))
        if not scored or scored[0].score < self._min_score:
            return OOXMLClassificationResult(
                status="unknown",
                predicted_software=None,
                candidates=tuple(scored),
                features=features,
            )

        top_score = scored[0].score
        top_matches = [c for c in scored if c.score == top_score]
        if len(top_matches) > 1:
            return OOXMLClassificationResult(
                status="ambiguous",
                predicted_software=None,
                candidates=tuple(scored),
                features=features,
            )

        return OOXMLClassificationResult(
            status="classified",
            predicted_software=top_matches[0].software,
            candidates=tuple(scored),
            features=features,
        )


@dataclass(frozen=True)
class OOXMLTamperingWarning:
    """Single mismatch or multi-provenance warning with explicit evidence (#51)."""

    code: str
    message: str
    basis: str


@dataclass(frozen=True)
class OOXMLTamperingReport:
    """Tampering analysis result for an OOXML archive (#51)."""

    tampering_suspected: bool
    warnings: Tuple[OOXMLTamperingWarning, ...]
    notes: Tuple[OOXMLTamperingWarning, ...] = ()
    limitation_note: str = (
        "Limitation: if an application rewrites the entire OOXML archive consistently, "
        "no structural tampering trace may remain."
    )

    def to_dict(self) -> Dict[str, Any]:
        """Serialize tampering report to a deterministic JSON-compatible dict."""
        return {
            "tampering_suspected": self.tampering_suspected,
            "warnings": [
                {"code": w.code, "message": w.message, "basis": w.basis} for w in self.warnings
            ],
            "notes": [{"code": n.code, "message": n.message, "basis": n.basis} for n in self.notes],
            "limitation_note": self.limitation_note,
        }


def _normalize_app_family(application: Optional[str]) -> Optional[str]:
    if not application:
        return None
    low = application.lower()
    if "python" in low or "openpyxl" in low:
        return "python-docx/openpyxl"
    if "libreoffice" in low or "openoffice" in low:
        return "LibreOffice"
    if "google" in low:
        return "Google Docs/Sheets"
    if "wps" in low or "kingsoft" in low:
        return "WPS Office"
    if "microsoft" in low or "word" in low or "excel" in low or "powerpoint" in low:
        return "Microsoft Office"
    return application.strip()


class OOXMLTamperingDetector:
    """Detect structural vs semantic mismatches and multi-source entry traces (#51)."""

    def analyze(
        self,
        features: OOXMLFeatureVector,
        classification: Optional[OOXMLClassificationResult] = None,
    ) -> OOXMLTamperingReport:
        """Analyze OOXML features and optional classification for tampering signals."""
        if not features.is_opc_package:
            return OOXMLTamperingReport(tampering_suspected=False, warnings=())

        warnings: List[OOXMLTamperingWarning] = []
        notes: List[OOXMLTamperingWarning] = []
        cls = classification or OOXMLClassifier().classify(features)

        claimed_raw = features.semantic_metadata.application
        claimed_family = _normalize_app_family(claimed_raw)
        app_sha256 = features.semantic_metadata.sha256
        library_template = (
            cls.status == "classified"
            and cls.predicted_software == _PYTHON_LABEL
            and app_sha256 == PYTHON_DOCX_DEFAULT_APP_XML_SHA256
        )
        if library_template:
            notes.append(
                OOXMLTamperingWarning(
                    code="app_xml_library_default_template",
                    message=(
                        f"docProps/app.xml claims '{claimed_raw}' but is byte-identical to the "
                        "default template shipped with python-docx; not treated as a mismatch."
                    ),
                    basis=(
                        f"semantic_metadata.sha256={app_sha256}; "
                        f"predicted_software={cls.predicted_software!r}"
                    ),
                )
            )
        elif claimed_family and cls.predicted_software and claimed_family != cls.predicted_software:
            warnings.append(
                OOXMLTamperingWarning(
                    code="app_xml_structure_mismatch",
                    message=(
                        f"docProps/app.xml claims '{claimed_raw}' ({claimed_family}), "
                        f"but ZIP structure classifies as '{cls.predicted_software}'."
                    ),
                    basis=(
                        f"semantic_metadata.application={claimed_raw!r}; "
                        f"predicted_software={cls.predicted_software!r}"
                    ),
                )
            )

        if 63 in features.version_made_by_values or 0x000A in features.cdh_extra_field_ids:
            warnings.append(
                OOXMLTamperingWarning(
                    code="archiver_repack_signature",
                    message=(
                        "Archive contains general-purpose archiver header traits "
                        "(e.g., 7-Zip version_made_by=63 or NTFS extra field 0x000A)."
                    ),
                    basis=(
                        f"version_made_by_values={list(features.version_made_by_values)}; "
                        f"cdh_extra_field_ids={list(features.cdh_extra_field_ids)}"
                    ),
                )
            )

        if len(features.version_made_by_values) > 1:
            warnings.append(
                OOXMLTamperingWarning(
                    code="mixed_version_made_by",
                    message="Entries have heterogeneous version_made_by values across CDH.",
                    basis=f"version_made_by_values={list(features.version_made_by_values)}",
                )
            )

        if features.has_dos_epoch_1980 and not features.all_dos_epoch_1980:
            warnings.append(
                OOXMLTamperingWarning(
                    code="mixed_dos_epoch_1980",
                    message=(
                        "Archive mixes fixed 1980-01-01 DOS timestamps with non-1980 timestamps, "
                        "suggesting partial entry modification or repacking."
                    ),
                    basis=(
                        f"has_dos_epoch_1980={features.has_dos_epoch_1980}; "
                        f"all_dos_epoch_1980={features.all_dos_epoch_1980}; "
                        f"timestamp_dispersion_seconds={features.timestamp_dispersion_seconds}"
                    ),
                )
            )

        return OOXMLTamperingReport(
            tampering_suspected=bool(warnings),
            warnings=tuple(warnings),
            notes=tuple(notes),
        )
