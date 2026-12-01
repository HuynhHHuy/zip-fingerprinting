"""Import manually created OOXML samples (Google Docs, WPS Office) into ooxml-corpus/v1 (#48)."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import sys
import tempfile
from typing import Any, Dict, List, Optional, Sequence

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from ooxml_corpus_schema import (  # noqa: E402
    NEUTRAL_AUTHOR,
    SCHEMA_ID,
    check_ooxml_docprops,
    validate_catalogue,
)


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _slug(value: str) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return cleaned or "manual"


def _atomic_json(path: Path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(payload, handle, indent=2, ensure_ascii=False)
            handle.write("\n")
        os.replace(tmp_path, path)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise


def _source_entries() -> List[Dict[str, Any]]:
    files = [
        "data/ooxml_corpus/sources/document.txt",
        "data/ooxml_corpus/sources/document.fodt",
        "data/ooxml_corpus/sources/sheet_summary.csv",
        "data/ooxml_corpus/sources/sheet_detail.csv",
        "data/ooxml_corpus/sources/workbook.fods",
    ]
    entries: List[Dict[str, Any]] = []
    for rel in files:
        raw = (ROOT / rel).read_bytes()
        entries.append(
            {
                "path": rel,
                "size": len(raw),
                "sha256": hashlib.sha256(raw).hexdigest(),
            }
        )
    return entries


def _load_or_init_catalogue(meta_path: Path) -> Dict[str, Any]:
    if meta_path.is_file():
        data = json.loads(meta_path.read_text(encoding="utf-8"))
        if isinstance(data, dict) and data:
            return data
    return {
        "schema": SCHEMA_ID,
        "task": "PH8-OOXML-001",
        "neutral_author": NEUTRAL_AUTHOR,
        "sources": _source_entries(),
        "bundles": {},
        "runs": [],
        "samples": [],
    }


def import_manual_sample(
    *,
    data_dir: Path,
    software_name: str,
    software_version: str,
    os_name: str,
    os_version: str,
    document_type: str,
    archive_path: Path,
    steps: Sequence[str],
    recorded_at: Optional[str] = None,
    screenshot_path: Optional[Path] = None,
    forbidden_terms: Sequence[str] = (),
    allowed_authors: Sequence[str] = (NEUTRAL_AUTHOR,),
) -> Dict[str, Any]:
    """Validate docProps, copy archive into data_dir, and record ooxml-corpus/v1 manual entry."""
    if not archive_path.is_file():
        raise FileNotFoundError(f"Archive not found: {archive_path}")

    violations = check_ooxml_docprops(
        archive_path,
        forbidden_terms=forbidden_terms,
        allowed_authors=allowed_authors,
    )
    if violations:
        raise ValueError("docProps sanitization failed: " + "; ".join(violations))

    token = secrets.token_hex(4)
    sample_id = f"manual-{_slug(software_name)}-{document_type}-{token}"
    dest_dir = data_dir / "ooxml_corpus" / f"manual-{token}"
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest_file = dest_dir / f"{sample_id}.{document_type}"
    shutil.copy2(archive_path, dest_file)

    raw = dest_file.read_bytes()
    ts = recorded_at or _utc_now_iso()
    record: Dict[str, Any] = {
        "id": sample_id,
        "software": {"name": software_name, "version": software_version},
        "os": {"name": os_name, "version": os_version},
        "document_type": document_type,
        "creation_mode": "manual",
        "steps": list(steps),
        "recorded_at": ts,
        "label": software_name,
        "label_basis": f"Manual collection checklist for {software_name} ({software_version})",
        "status": "generated",
        "path": dest_file.relative_to(data_dir).as_posix(),
        "size": len(raw),
        "sha256": hashlib.sha256(raw).hexdigest(),
        "docprops_clean": True,
    }
    if screenshot_path is not None and screenshot_path.is_file():
        shot_raw = screenshot_path.read_bytes()
        record["version_screenshot_sha256"] = hashlib.sha256(shot_raw).hexdigest()

    meta_path = data_dir / "ooxml_metadata.json"
    catalogue = _load_or_init_catalogue(meta_path)
    catalogue.setdefault("samples", []).append(record)
    errors = validate_catalogue(catalogue)
    if errors:
        raise ValueError("Catalogue validation failed: " + "; ".join(errors))
    _atomic_json(meta_path, catalogue)
    return record


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=ROOT / "data")
    parser.add_argument("--software", required=True)
    parser.add_argument("--version", required=True)
    parser.add_argument("--os-name", required=True)
    parser.add_argument("--os-version", required=True)
    parser.add_argument("--doc-type", choices=("docx", "xlsx"), required=True)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--step", action="append", required=True)
    parser.add_argument("--recorded-at", default=None)
    parser.add_argument("--screenshot", type=Path, default=None)
    parser.add_argument("--forbid", action="append", default=[])
    parser.add_argument("--allow-author", action="append", default=None)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    allowed = tuple(args.allow_author) if args.allow_author else (NEUTRAL_AUTHOR,)
    try:
        record = import_manual_sample(
            data_dir=args.data_dir,
            software_name=args.software,
            software_version=args.version,
            os_name=args.os_name,
            os_version=args.os_version,
            document_type=args.doc_type,
            archive_path=args.archive,
            steps=args.step,
            recorded_at=args.recorded_at,
            screenshot_path=args.screenshot,
            forbidden_terms=args.forbid,
            allowed_authors=allowed,
        )
    except (OSError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print(f"OK: imported {record['id']} ({record['sha256'][:12]})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
