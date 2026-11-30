"""Schema validator and docProps sanitizer for OOXML corpus (PH8-OOXML-001a, #46)."""

from __future__ import annotations

import argparse
from datetime import datetime
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import sys
from typing import Any, Sequence
import xml.etree.ElementTree as ET
import zipfile

SCHEMA_ID = "ooxml-corpus/v1"
NEUTRAL_AUTHOR = "Nhom10"
ALLOWED_CREATION_MODES = frozenset({"automated", "manual"})
ALLOWED_DOC_TYPES = frozenset({"docx", "xlsx"})
ALLOWED_STATUSES = frozenset({"generated", "skipped", "failed"})
MAX_XML_BYTES = 1_048_576

_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_PERSONAL_PATH_RE = re.compile(r"(?:[A-Za-z]:\\Users\\|/(?:Users|home)/[^\s/\"']+|\\\\[^\\\s]+\\)")
_DOCPROPS_TARGETS = frozenset({"docprops/core.xml", "docprops/app.xml", "docprops/custom.xml"})
_IDENTITY_LOCAL_NAMES = frozenset({"creator", "lastModifiedBy", "Manager", "Company"})


def _is_non_empty_str(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _is_positive_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def _is_safe_rel_posix_path(path_str: Any) -> bool:
    if not _is_non_empty_str(path_str) or "\\" in path_str or path_str.startswith("/"):
        return False
    posix = PurePosixPath(path_str)
    if posix.is_absolute() or ".." in posix.parts:
        return False
    return True


def _validate_iso8601(value: Any) -> bool:
    if not _is_non_empty_str(value):
        return False
    try:
        datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return False
    return True


def validate_catalogue(data: dict[str, Any], root: Path | None = None) -> list[str]:
    """Validate an ooxml-corpus/v1 metadata dictionary."""
    errors: list[str] = []
    if not isinstance(data, dict):
        return ["Catalogue root must be a JSON object."]

    if data.get("schema") != SCHEMA_ID:
        errors.append(f"schema must equal {SCHEMA_ID!r}.")
    if not _is_non_empty_str(data.get("neutral_author")):
        errors.append("neutral_author must be a non-empty string.")
    if not isinstance(data.get("bundles"), dict):
        errors.append("bundles must be an object.")
    if not isinstance(data.get("runs"), list):
        errors.append("runs must be an array.")

    sources = data.get("sources")
    if not isinstance(sources, list) or not sources:
        errors.append("sources must be a non-empty array.")
    else:
        for idx, src in enumerate(sources):
            prefix = f"sources[{idx}]"
            if not isinstance(src, dict):
                errors.append(f"{prefix} must be an object.")
                continue
            rel_path = src.get("path")
            sha256 = src.get("sha256")
            size = src.get("size")
            if not _is_safe_rel_posix_path(rel_path):
                errors.append(f"{prefix}.path must be a safe relative POSIX path.")
            if not isinstance(sha256, str) or not _SHA256_RE.match(sha256):
                errors.append(f"{prefix}.sha256 must be a 64-char lowercase hex string.")
            if not _is_positive_int(size):
                errors.append(f"{prefix}.size must be a positive integer.")
            if (
                root is not None
                and _is_safe_rel_posix_path(rel_path)
                and isinstance(sha256, str)
                and _SHA256_RE.match(sha256)
                and _is_positive_int(size)
            ):
                resolved = root / PurePosixPath(rel_path)
                if not resolved.is_file():
                    errors.append(f"{prefix} file not found: {rel_path}")
                else:
                    raw = resolved.read_bytes()
                    actual_sha = hashlib.sha256(raw).hexdigest()
                    if len(raw) != size:
                        errors.append(
                            f"{prefix}.size mismatch for {rel_path}: "
                            f"expected {size}, actual {len(raw)}."
                        )
                    if actual_sha != sha256:
                        errors.append(
                            f"{prefix}.sha256 mismatch for {rel_path}: "
                            f"expected {sha256}, actual {actual_sha}."
                        )

    samples = data.get("samples")
    if not isinstance(samples, list):
        errors.append("samples must be an array.")
        return errors

    seen_ids: set[str] = set()
    for idx, sample in enumerate(samples):
        prefix = f"samples[{idx}]"
        if not isinstance(sample, dict):
            errors.append(f"{prefix} must be an object.")
            continue

        sample_id = sample.get("id")
        if not _is_non_empty_str(sample_id):
            errors.append(f"{prefix}.id must be a non-empty string.")
        elif sample_id in seen_ids:
            errors.append(f"{prefix}.id is duplicated: {sample_id!r}.")
        else:
            seen_ids.add(sample_id)

        for obj_key in ("software", "os"):
            obj = sample.get(obj_key)
            if not isinstance(obj, dict):
                errors.append(f"{prefix}.{obj_key} must be an object.")
            else:
                if not _is_non_empty_str(obj.get("name")):
                    errors.append(f"{prefix}.{obj_key}.name must be a non-empty string.")
                if not _is_non_empty_str(obj.get("version")):
                    errors.append(f"{prefix}.{obj_key}.version must be a non-empty string.")

        doc_type = sample.get("document_type")
        if doc_type not in ALLOWED_DOC_TYPES:
            errors.append(f"{prefix}.document_type must be one of {sorted(ALLOWED_DOC_TYPES)}.")

        mode = sample.get("creation_mode")
        if mode not in ALLOWED_CREATION_MODES:
            errors.append(
                f"{prefix}.creation_mode must be one of {sorted(ALLOWED_CREATION_MODES)}."
            )
        elif mode == "automated":
            argv = sample.get("argv")
            if (
                not isinstance(argv, list)
                or not argv
                or not all(_is_non_empty_str(arg) for arg in argv)
            ):
                errors.append(f"{prefix}.argv must be a non-empty list of strings.")
        elif mode == "manual":
            steps = sample.get("steps")
            if (
                not isinstance(steps, list)
                or not steps
                or not all(_is_non_empty_str(step) for step in steps)
            ):
                errors.append(f"{prefix}.steps must be a non-empty list of strings.")
            if not _validate_iso8601(sample.get("recorded_at")):
                errors.append(f"{prefix}.recorded_at must be a valid ISO-8601 timestamp.")

        if not _is_non_empty_str(sample.get("label")):
            errors.append(f"{prefix}.label must be a non-empty string.")
        if not _is_non_empty_str(sample.get("label_basis")):
            errors.append(f"{prefix}.label_basis must be a non-empty string.")

        status = sample.get("status")
        if status not in ALLOWED_STATUSES:
            errors.append(f"{prefix}.status must be one of {sorted(ALLOWED_STATUSES)}.")
        elif status == "generated":
            if not _is_safe_rel_posix_path(sample.get("path")):
                errors.append(f"{prefix}.path must be a safe relative POSIX path.")
            sha = sample.get("sha256")
            if not isinstance(sha, str) or not _SHA256_RE.match(sha):
                errors.append(f"{prefix}.sha256 must be a 64-char lowercase hex string.")
            if not _is_positive_int(sample.get("size")):
                errors.append(f"{prefix}.size must be a positive integer.")
            if sample.get("docprops_clean") is not True:
                errors.append(f"{prefix}.docprops_clean must be true for generated samples.")
        else:
            if not _is_non_empty_str(sample.get("reason")):
                errors.append(f"{prefix}.reason must be a non-empty string for {status}.")

    return errors


def _scan_text(
    text: str,
    member: str,
    location: str,
    forbidden_terms: Sequence[str],
    violations: list[str],
) -> None:
    if not text:
        return
    if _EMAIL_RE.search(text):
        violations.append(f"{member} ({location}): leaked email address detected.")
    if _PERSONAL_PATH_RE.search(text):
        violations.append(f"{member} ({location}): leaked personal filesystem path detected.")
    lowered = text.lower()
    for term in forbidden_terms:
        if term and term.lower() in lowered:
            violations.append(f"{member} ({location}): forbidden term {term!r} detected.")


def check_ooxml_docprops(
    archive_path: Path,
    *,
    forbidden_terms: Sequence[str] = (),
    allowed_authors: Sequence[str] = (NEUTRAL_AUTHOR,),
) -> list[str]:
    """Inspect docProps XML members inside an OOXML ZIP without extracting to disk."""
    violations: list[str] = []
    allowed_set = {author.strip() for author in allowed_authors if author.strip()}

    try:
        with zipfile.ZipFile(archive_path, "r") as zf:
            for info in zf.infolist():
                norm_name = info.filename.replace("\\", "/").lstrip("/")
                if norm_name.lower() not in _DOCPROPS_TARGETS:
                    continue
                if info.file_size > MAX_XML_BYTES:
                    violations.append(
                        f"{info.filename}: size {info.file_size} exceeds {MAX_XML_BYTES} bytes."
                    )
                    continue
                raw = zf.read(info.filename)
                if len(raw) > MAX_XML_BYTES:
                    violations.append(
                        f"{info.filename}: payload {len(raw)} exceeds {MAX_XML_BYTES} bytes."
                    )
                    continue
                lower_raw = raw.lower()
                if b"<!doctype" in lower_raw or b"<!entity" in lower_raw:
                    violations.append(f"{info.filename}: disallowed DTD/ENTITY declaration in XML.")
                    continue
                try:
                    root = ET.fromstring(raw)
                except ET.ParseError as exc:
                    violations.append(f"{info.filename}: malformed XML ({exc}).")
                    continue

                for elem in root.iter():
                    local = elem.tag.rsplit("}", 1)[-1]
                    if elem.text is not None:
                        _scan_text(
                            elem.text,
                            info.filename,
                            f"element <{local}>",
                            forbidden_terms,
                            violations,
                        )
                    if elem.tail is not None:
                        _scan_text(
                            elem.tail,
                            info.filename,
                            f"tail <{local}>",
                            forbidden_terms,
                            violations,
                        )
                    for attr_name, attr_val in elem.attrib.items():
                        _scan_text(
                            attr_val,
                            info.filename,
                            f"@{attr_name}",
                            forbidden_terms,
                            violations,
                        )
                    if local in _IDENTITY_LOCAL_NAMES and elem.text and elem.text.strip():
                        val = elem.text.strip()
                        if val not in allowed_set:
                            violations.append(
                                f"{info.filename}: non-neutral <{local}> value {val!r}."
                            )
    except (OSError, zipfile.BadZipFile) as exc:
        violations.append(f"{archive_path}: cannot read OOXML archive ({exc}).")

    return violations


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    val_p = subparsers.add_parser("validate", help="Validate an ooxml-corpus/v1 JSON file.")
    val_p.add_argument("metadata", type=Path, help="Path to ooxml_metadata.json.")
    val_p.add_argument(
        "--root",
        type=Path,
        default=None,
        help="Optional repository root to verify source sizes and SHA-256 digests.",
    )

    doc_p = subparsers.add_parser(
        "check-docprops",
        help="Check docProps/core.xml, app.xml, custom.xml inside an OOXML archive.",
    )
    doc_p.add_argument("archive", type=Path, help="Path to .docx or .xlsx archive.")
    doc_p.add_argument(
        "--forbid",
        action="append",
        default=[],
        help="Case-insensitive forbidden term (repeatable).",
    )
    doc_p.add_argument(
        "--allow-author",
        action="append",
        default=None,
        help=f"Allowed author name (repeatable, defaults to {NEUTRAL_AUTHOR!r}).",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    if args.command == "validate":
        try:
            data = json.loads(args.metadata.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            print(f"ERROR: cannot load {args.metadata}: {exc}", file=sys.stderr)
            return 1
        errors = validate_catalogue(data, root=args.root)
        if errors:
            for err in errors:
                print(f"ERROR: {err}", file=sys.stderr)
            return 1
        print(f"OK: {args.metadata} is valid ({SCHEMA_ID}).")
        return 0

    if args.command == "check-docprops":
        allowed = tuple(args.allow_author) if args.allow_author else (NEUTRAL_AUTHOR,)
        violations = check_ooxml_docprops(
            args.archive,
            forbidden_terms=args.forbid,
            allowed_authors=allowed,
        )
        if violations:
            for v in violations:
                print(f"VIOLATION: {v}", file=sys.stderr)
            return 1
        print(f"OK: {args.archive} docProps are clean.")
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
