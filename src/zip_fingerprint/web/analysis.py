"""Analysis layer of the local web demo.

Pure functions over in-memory bytes. They only call the library that the CLI
uses (parser -> extractor -> hasher -> classifier -> provenance); no rule or
classifier logic lives here, so the demo cannot drift from the evaluated code.
"""

import hashlib
import struct
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from zip_fingerprint.baseline import compare_archives
from zip_fingerprint.classifier import AutomatedClassifier
from zip_fingerprint.constants import HostOS
from zip_fingerprint.decompression import DecompressionAnalyzer
from zip_fingerprint.exceptions import ZipFingerprintError
from zip_fingerprint.extractor import StructuralFeatureExtractor
from zip_fingerprint.hasher import build_canonical_fingerprint
from zip_fingerprint.models import ExtraFieldBlock, ZipArchiveRecord
from zip_fingerprint.observed_rules import get_observed_catalog, get_observed_rules
from zip_fingerprint.ooxml import OOXMLClassifier, OOXMLFeatureExtractor, OOXMLTamperingDetector
from zip_fingerprint.parser import ZipBinaryParser
from zip_fingerprint.provenance import ProvenanceTracker
from zip_fingerprint.rules import get_all_rules

LFH_FIXED_SIZE = 30

EXTRA_FIELD_NAMES = {
    0x0001: "ZIP64",
    0x000A: "NTFS",
    0x5455: "Extended Timestamp",
    0x5855: "Info-ZIP Unix (cũ)",
    0x7075: "Unicode Path",
    0x7875: "Unix UID/GID",
    0x9901: "AES",
    0xCAFE: "JAR",
}


class AnalysisError(ValueError):
    """Input is not an archive this demo can analyze."""


def _parse(data: bytes) -> ZipArchiveRecord:
    try:
        with ZipBinaryParser(data) as parser:
            return parser.parse()
    except (ZipFingerprintError, ValueError, OSError, struct.error, IndexError) as exc:
        raise AnalysisError(f"Không đọc được cấu trúc ZIP: {exc}") from exc


def _extras(blocks: Sequence[ExtraFieldBlock]) -> List[Dict[str, Any]]:
    return [
        {
            "id": f"0x{b.header_id:04X}",
            "name": EXTRA_FIELD_NAMES.get(b.header_id, "Không rõ"),
            "size": b.data_size,
        }
        for b in blocks
    ]


def _host_os_name(code: int) -> str:
    try:
        return HostOS(code).name
    except ValueError:
        return f"UNKNOWN_{code}"


def structure_of(archive: ZipArchiveRecord) -> Dict[str, Any]:
    """Header-level layout of an archive, in central-directory order."""
    lfh_by_offset = {lfh.offset: lfh for lfh in archive.local_file_headers}
    entries = []
    for cdh in archive.central_directory_headers:
        lfh = lfh_by_offset.get(cdh.local_header_offset)
        data_start = None
        data_end = None
        if lfh is not None:
            data_start = (
                lfh.offset + LFH_FIXED_SIZE + lfh.file_name_length + lfh.extra_field_length
            )
            data_end = data_start + cdh.compressed_size
        entries.append(
            {
                "name": cdh.file_name,
                "lfh_offset": cdh.local_header_offset,
                "cdh_offset": cdh.offset,
                "data_start": data_start,
                "data_end": data_end,
                "compressed_size": cdh.compressed_size,
                "uncompressed_size": cdh.uncompressed_size,
                "compression_method": cdh.compression_method,
                "version_made_by": cdh.version_made_by,
                "made_by_os": cdh.version_made_by >> 8,
                "made_by_os_name": _host_os_name(cdh.version_made_by >> 8),
                "made_by_version": cdh.version_made_by & 0xFF,
                "extract_version": cdh.extract_version,
                "gp_bit_flag": cdh.gp_bit_flag,
                "data_descriptor": (
                    bool(lfh.has_data_descriptor) if lfh else bool(cdh.gp_bit_flag & 0x8)
                ),
                "utf8_flag": bool(cdh.gp_bit_flag & 0x800),
                "is_directory": cdh.file_name.endswith("/"),
                "lfh_extra": _extras(lfh.extra_fields) if lfh else [],
                "cdh_extra": _extras(cdh.extra_fields),
            }
        )
    eocd = archive.eocd
    return {
        "file_size": archive.file_size,
        "entries": entries,
        "central_directory": {"offset": eocd.cd_start_offset, "size": eocd.cd_size},
        "eocd": {
            "offset": eocd.offset,
            "total_entries": eocd.total_entries,
            "cd_start_offset": eocd.cd_start_offset,
            "cd_size": eocd.cd_size,
            "comment_length": eocd.comment_length,
        },
    }


def _candidate_dicts(candidates: Sequence[Any]) -> List[Dict[str, Any]]:
    return [
        {
            "target_os": c.target_os,
            "application": c.application,
            "confidence": c.confidence,
            "weight_tier": c.weight_tier,
            "matched_rules": list(c.matched_rules),
            "notes": list(c.notes),
        }
        for c in candidates
    ]


def decide(candidates: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """Top-1 decision with the evaluator's rules (experiments/evaluate_classifier.py).

    Ties on the best score between different labels are AMBIGUOUS; an empty list is
    UNKNOWN; two profiles that share a label count as one prediction. The OS is
    decided the same way over the tied labels' operating systems.
    """
    if not candidates:
        return {"decision": "UNKNOWN", "label": None, "os": None, "confidence": None}
    best = max(float(c["confidence"]) for c in candidates)
    tops = list(
        dict.fromkeys(
            f"{c['target_os']}/{c['application']}"
            for c in candidates
            if float(c["confidence"]) == best
        )
    )
    systems = {label.split("/", 1)[0] for label in tops}
    return {
        "decision": "predicted" if len(tops) == 1 else "AMBIGUOUS",
        "label": tops[0] if len(tops) == 1 else None,
        "os": next(iter(systems)) if len(systems) == 1 else None,
        "confidence": best,
        "tied_labels": tops,
    }


def _classify(features: Dict[str, Any], observed: bool) -> Dict[str, Any]:
    classifier = AutomatedClassifier(rules=get_observed_catalog() if observed else None)
    candidates = _candidate_dicts(classifier.classify(features))
    verdict = decide(candidates)
    verdict["candidates"] = candidates
    return verdict


def analyze_bytes(name: str, data: bytes) -> Dict[str, Any]:
    """Full single-archive analysis: structure, fingerprint, both catalogs, provenance."""
    archive = _parse(data)
    sha256 = hashlib.sha256(data).hexdigest()
    try:
        features = StructuralFeatureExtractor(archive).extract()
        fingerprint = build_canonical_fingerprint(features, sha256_content=sha256)
        provenance = ProvenanceTracker(archive).analyze().to_dict()
    except (ZipFingerprintError, ValueError, struct.error, IndexError) as exc:
        raise AnalysisError(f"Không trích được đặc trưng: {exc}") from exc
    structure = structure_of(archive)
    is_opc = any(e["name"].lower() == "[content_types].xml" for e in structure["entries"])
    return {
        "name": name,
        "sha256": sha256,
        "structure": structure,
        "fingerprint": fingerprint.model_dump(mode="json"),
        "classification": {
            "paper": _classify(features, observed=False),
            "observed": _classify(features, observed=True),
        },
        "provenance": provenance,
        "ooxml": ooxml_bytes(name, data) if is_opc else None,
    }


def compare_bytes(before: Tuple[str, bytes], after: Tuple[str, bytes]) -> Dict[str, Any]:
    """Baseline comparison (header-only Case 2 evidence) plus both archives' structure."""
    old = _parse(before[1])
    new = _parse(after[1])
    comparison = compare_archives(old, new)
    tracker = ProvenanceTracker(new, rules=get_all_rules() + get_observed_rules())
    return {
        "before": {"name": before[0], "structure": structure_of(old)},
        "after": {"name": after[0], "structure": structure_of(new)},
        "baseline": comparison.to_dict(),
        "provenance": tracker.analyze().to_dict(),
    }


def ooxml_bytes(name: str, data: bytes) -> Dict[str, Any]:
    """OOXML authoring-software classification and tampering check.

    The extractor reads docProps/app.xml from a path, so the bytes go to a private
    temporary file that is removed before this function returns.
    """
    _parse(data)  # reject non-ZIP input with the same error as the other endpoints
    suffix = Path(name).suffix if Path(name).suffix in {".docx", ".xlsx", ".pptx"} else ".zip"
    with tempfile.TemporaryDirectory(prefix="zipfp-web-") as tmp:
        target = Path(tmp) / f"upload{suffix}"
        target.write_bytes(data)
        try:
            features = OOXMLFeatureExtractor(target).extract()
            result = OOXMLClassifier().classify(features)
            tampering = OOXMLTamperingDetector().analyze(features, result)
        except (ZipFingerprintError, ValueError, OSError) as exc:
            raise AnalysisError(f"Không phân tích được OOXML: {exc}") from exc
    payload = result.to_dict()
    payload["is_opc_package"] = features.is_opc_package
    payload["document_type"] = features.document_type
    payload["tampering"] = tampering.to_dict()
    payload["features"]["file_path"] = name  # not the temporary path
    return payload


def bmac_lookup(pattern: str, entry_type: str, extra: Optional[str]) -> Dict[str, Any]:
    """Table 8 lookup; raises ValueError on malformed input."""
    candidates = DecompressionAnalyzer().identify_decompressor(
        observed_bmac=pattern, entry_type=entry_type, extra_field=extra
    )
    return {
        "pattern": "".join(pattern.upper().split()),
        "entry_type": entry_type,
        "extra_field": extra,
        "candidates": candidates,
    }
