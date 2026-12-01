"""OOXML (OPC) structural and semantic feature extraction (PH8-OOXML-002, #49)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union
import xml.etree.ElementTree as ET
import zipfile

from zip_fingerprint.extractor import dos_to_datetime
from zip_fingerprint.models import ZipArchiveRecord
from zip_fingerprint.parser import ZipBinaryParser

MAX_XML_BYTES = 1_048_576
DOS_EPOCH_1980_DATE = 0x0021
_DOCPROPS_APP = "docprops/app.xml"
_CONTENT_TYPES = "[content_types].xml"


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
            "semantic_metadata": {
                "application": self.semantic_metadata.application,
                "app_version": self.semantic_metadata.app_version,
                "source_member": self.semantic_metadata.source_member,
                "mutable": self.semantic_metadata.mutable,
                "note": self.semantic_metadata.note,
                "parse_error": self.semantic_metadata.parse_error,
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
            root = ET.fromstring(raw)
    except (OSError, zipfile.BadZipFile, ET.ParseError) as exc:
        return OOXMLSemanticMetadata(parse_error=str(exc))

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
        )
