"""Generate the deterministic held-out source tree (PH7-EVAL-002/A3, #44).

The tree is the one frozen in section 4.1 of
``docs/research/eval-002-heldout-preregistration.md``. It uses the standard library only and
contains no personal data. Only atime/mtime are fixed, not creation/change time.

Nothing is generated on import. ``--output`` is required so that the official held-out set is
never produced by accident: generate it only after the observed Windows profiles (#43) are
merged and the pre-registration is frozen.

Layout written under ``--output``::

    manifest.json          (sibling of the tree, so archivers never pack it)
    heldout/...            (the tree of section 4.1)
"""

import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import random
import struct
import sys
from typing import Any, Dict, List, Set
import unicodedata
import zipfile
import zlib

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from prepare_corpus import _check_existing  # noqa: E402

FIXED_NS = 1795867200000000000  # 2026-11-28 12:00:00 UTC
# DOS ZIP timestamps have no timezone and 2-second resolution.
ZIP_TIME = (2026, 11, 28, 12, 0, 0)
TREE = "heldout"
MANIFEST = "manifest.json"
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
VIETNAMESE_NAME = unicodedata.normalize("NFC", "ghi-chú-tiếng-Việt.txt")
KOREAN_NAME = unicodedata.normalize("NFC", "문서.txt")


def _report() -> bytes:
    lines = [
        f"Report 2026 line {i:03d}: held-out evaluation fixture, "
        f"sequence {(i * 7919) % 10007:05d}."
        for i in range(90)
    ]
    return ("\n".join(lines) + "\n").encode("ascii")


def _table() -> bytes:
    rows = ["id,site,value,note"]
    rows += [f"{i},site-{i % 7},{(i * 37) % 101},fixture row {i}" for i in range(1, 41)]
    return ("\n".join(rows) + "\n").encode("ascii")


def _png() -> bytes:
    """Valid 141x141 grayscale PNG with seeded noise, hard to compress (about 20 KB).

    Level-0 zlib keeps the bytes identical across zlib implementations.
    """
    width = height = 141
    noise = random.Random(20261128)
    rows = b"".join(b"\x00" + noise.randbytes(width) for _ in range(height))

    def chunk(kind: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(kind + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", crc)

    header = struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0)
    return (
        PNG_SIGNATURE
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(rows, 0))
        + chunk(b"IEND", b"")
    )


def _inner_zip() -> bytes:
    """Nested ZIP written with Python's zipfile, method 8 (deflate).

    Compression level 0 emits stored deflate blocks, so the bytes do not depend on the zlib
    build while the entry is still a method-8 entry.
    """
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        info = zipfile.ZipInfo("nested.txt", date_time=ZIP_TIME)
        info.compress_type = zipfile.ZIP_DEFLATED
        info.create_system = 0
        info.create_version = 20
        info.extract_version = 20
        info.external_attr = 0x20
        archive.writestr(info, b"Nested held-out ZIP fixture.\n" * 20, compresslevel=0)
    return buffer.getvalue()


def heldout_payloads(ascii_only: bool = False) -> Dict[str, bytes]:
    """File payloads keyed by POSIX path relative to the output directory.

    ``ascii_only`` drops the Vietnamese and Korean files (pre-registration amendment 2.2): the
    tree for Compressed folder, whose zipfldr rejects names outside the OEM code page.
    """
    payloads = {
        f"{TREE}/report-2026.txt": _report(),
        f"{TREE}/data/table.csv": _table(),
        f"{TREE}/data/photo.png": _png(),
        f"{TREE}/archive/inner.zip": _inner_zip(),
        f"{TREE}/{VIETNAMESE_NAME}": "Tập kiểm tra độc lập\n".encode("utf-8"),
        f"{TREE}/{KOREAN_NAME}": "독립 검증 세트\n".encode("utf-8"),
    }
    if ascii_only:
        payloads = {name: data for name, data in payloads.items() if name.isascii()}
    return payloads


def heldout_directories(payloads: Dict[str, bytes]) -> Set[str]:
    directories = {f"{TREE}/data/empty"}
    for name in payloads:
        directories.update(p.as_posix() for p in Path(name).parents if p != Path("."))
    return directories


def heldout_manifest(ascii_only: bool = False) -> Dict[str, Any]:
    """Build the manifest in memory, with sorted inventory, sizes, SHA-256 and CRC-32."""
    payloads = heldout_payloads(ascii_only)
    directories = heldout_directories(payloads)
    entries: List[Dict[str, Any]] = []
    for name in sorted(directories | payloads.keys()):
        if name in directories:
            entries.append({"path": name, "type": "directory"})
        else:
            data = payloads[name]
            entries.append(
                {
                    "path": name,
                    "type": "file",
                    "size": len(data),
                    "sha256": hashlib.sha256(data).hexdigest(),
                    "crc32": f"{zlib.crc32(data) & 0xFFFFFFFF:08x}",
                }
            )
    return {
        "schema_version": 1,
        "set": "heldout",
        "tree": "ascii_only" if ascii_only else "full",
        "description": (
            "Deterministic held-out source tree frozen in section 4.1 of the #22 "
            "pre-registration; synthetic, no personal data."
            + (
                " ASCII-only variant of amendment 2.2: the Vietnamese and Korean files are "
                "omitted for Compressed folder."
                if ascii_only
                else ""
            )
        ),
        "timestamp_utc": "2026-11-28T12:00:00Z",
        "timestamp_fields": ["atime", "mtime"],
        "timestamp_exclusions": ["creation_time", "change_time"],
        "zip_timestamp": "2026-11-28T12:00:00 (DOS, no timezone)",
        "entries": entries,
    }


def _set_times(path: Path) -> None:
    os.utime(path, ns=(FIXED_NS, FIXED_NS))
    info = path.stat()
    if info.st_atime_ns != FIXED_NS or info.st_mtime_ns != FIXED_NS:
        raise ValueError(f"Filesystem did not retain exact atime/mtime: {path}")


def create_heldout_tree(target_dir: Path, ascii_only: bool = False) -> Dict[str, Any]:
    """Write the tree and its manifest; refuse unknown existing data before any write.

    Re-running restores owned files and timestamps; nothing is deleted. Reads or copies can
    change atime, so regenerate right before an experiment.
    """
    target = Path(os.path.abspath(target_dir))
    payloads = heldout_payloads(ascii_only)
    directories = heldout_directories(payloads)
    manifest = heldout_manifest(ascii_only)
    owned_files = set(payloads) | {MANIFEST}
    _check_existing(target, directories, owned_files)
    manifest_bytes = (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    for name in sorted(directories):
        (target / name).mkdir(parents=True, exist_ok=True)
    for name, data in payloads.items():
        (target / name).write_bytes(data)
    (target / MANIFEST).write_bytes(manifest_bytes)
    # Also catches filesystems that silently normalize the requested Unicode names.
    _check_existing(target, directories, owned_files)
    for name in sorted(owned_files):
        _set_times(target / name)
    for name in sorted(directories, key=lambda value: value.count("/"), reverse=True):
        _set_times(target / name)
    _set_times(target)
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--ascii-only",
        action="store_true",
        help="omit the Vietnamese and Korean files (amendment 2.2, Compressed folder only)",
    )
    args = parser.parse_args()
    try:
        create_heldout_tree(args.output, ascii_only=args.ascii_only)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"Held-out tree generation failed: {exc}\n")
    print(f"Held-out source tree created at: {ascii(str(args.output))}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
