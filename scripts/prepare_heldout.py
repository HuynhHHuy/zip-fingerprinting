"""Generate the deterministic held-out source tree (PH7-EVAL-002/A3, #44; round 2, #74).

Two tree sets exist, each frozen in section 4.1 of its pre-registration:

- ``heldout`` (default): ``docs/research/eval-002-heldout-preregistration.md``;
- ``heldout2``: ``docs/research/eval-002-round2-preregistration.md``, every name and payload
  differs from ``heldout``.

It uses the standard library only and contains no personal data. Only atime/mtime are fixed,
not creation/change time.

Nothing is generated on import. ``--output`` is required so that the official held-out set is
never produced by accident: generate it only after the observed Windows profiles (#43) are
merged and the pre-registration is frozen.

Layout written under ``--output``::

    manifest.json          (sibling of the tree, so archivers never pack it)
    heldout/... or heldout2/...   (the tree of section 4.1)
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
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Set, Tuple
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


DEFAULT_SET = "heldout"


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


def _png(seed: int = 20261128, width: int = 141, height: int = 141) -> bytes:
    """Valid grayscale PNG with seeded noise, hard to compress (about 20 KB at 141x141).

    Level-0 zlib keeps the bytes identical across zlib implementations.
    """
    noise = random.Random(seed)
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


def _round1_files() -> Dict[str, bytes]:
    return {
        "report-2026.txt": _report(),
        "data/table.csv": _table(),
        "data/photo.png": _png(),
        "archive/inner.zip": _inner_zip(),
        VIETNAMESE_NAME: "Tập kiểm tra độc lập\n".encode("utf-8"),
        KOREAN_NAME: "독립 검증 세트\n".encode("utf-8"),
    }


# --------------------------------------------------------------------------- round 2 (#74)

ZIP_TIME_2 = (2026, 12, 9, 12, 0, 0)


def _notes_2027() -> bytes:
    lines = [
        f"Notes 2027 entry {i:03d}: round-two held-out fixture, "
        f"checksum {(i * 104729) % 99991:05d}."
        for i in range(75)
    ]
    return ("\n".join(lines) + "\n").encode("ascii")


def _values_tsv() -> bytes:
    rows = ["key\tregion\tamount\tcomment"]
    rows += [
        f"k{i:02d}\tregion-{chr(65 + i % 5)}\t{(i * 53) % 97}\tround two row {i}"
        for i in range(1, 31)
    ]
    return ("\n".join(rows) + "\n").encode("ascii")


def _bundle_zip() -> bytes:
    """Nested ZIP of round 2: Python's zipfile, method 8 with level-0 (stored) deflate blocks."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        info = zipfile.ZipInfo("bundle-readme.txt", date_time=ZIP_TIME_2)
        info.compress_type = zipfile.ZIP_DEFLATED
        info.create_system = 0
        info.create_version = 20
        info.extract_version = 20
        info.external_attr = 0x20
        archive.writestr(info, b"Round-two nested ZIP fixture.\n" * 24, compresslevel=0)
    return buffer.getvalue()


def _round2_files() -> Dict[str, bytes]:
    return {
        "notes-2027.txt": _notes_2027(),
        "media/values.tsv": _values_tsv(),
        "media/chart.png": _png(seed=20261209),
        "nested/bundle.zip": _bundle_zip(),
        unicodedata.normalize("NFC", "bảng-tóm-tắt.txt"): "Bảng tóm tắt vòng hai\n".encode("utf-8"),
        unicodedata.normalize("NFC", "보고서.txt"): "두 번째 검증 보고서\n".encode("utf-8"),
    }


# --------------------------------------------------------------------------- #78 (round B2)

ZIP_TIME_3 = (2026, 12, 10, 12, 0, 0)


def _memo_2028() -> bytes:
    lines = [
        f"Memo 2028 line {i:03d}: unicode-variant held-out fixture, "
        f"tally {(i * 7919) % 65521:05d}."
        for i in range(80)
    ]
    return ("\n".join(lines) + "\n").encode("ascii")


def _ledger_tsv() -> bytes:
    rows = ["entry\tbranch\tunits\tremark"]
    rows += [
        f"e{i:02d}\tbranch-{chr(75 + i % 7)}\t{(i * 61) % 89}\tround three line {i}"
        for i in range(1, 33)
    ]
    return ("\n".join(rows) + "\n").encode("ascii")


def _pack_zip() -> bytes:
    """Nested ZIP of #78: Python's zipfile, method 8 with level-0 (stored) deflate blocks."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        info = zipfile.ZipInfo("pack-readme.txt", date_time=ZIP_TIME_3)
        info.compress_type = zipfile.ZIP_DEFLATED
        info.create_system = 0
        info.create_version = 20
        info.extract_version = 20
        info.external_attr = 0x20
        archive.writestr(info, b"Round-three nested ZIP fixture.\n" * 24, compresslevel=0)
    return buffer.getvalue()


def _round3_files() -> Dict[str, bytes]:
    return {
        "memo-2028.txt": _memo_2028(),
        "assets/ledger.tsv": _ledger_tsv(),
        "assets/plot.png": _png(seed=20261210),
        "archive/pack.zip": _pack_zip(),
        unicodedata.normalize("NFC", "ghi-chú-kiểm-tra.txt"): (
            "Ghi chú kiểm tra vòng ba\n".encode("utf-8")
        ),
        unicodedata.normalize("NFC", "검증-메모.txt"): "세 번째 검증 메모\n".encode("utf-8"),
    }


@dataclass(frozen=True)
class TreeSet:
    """One frozen source tree: its name is also the top folder and the catalogue ``set``."""

    name: str
    fixed_ns: int
    timestamp_utc: str
    zip_timestamp: str
    files: Callable[[], Dict[str, bytes]]
    empty_dirs: Tuple[str, ...]
    description: str
    ascii_note: str


TREE_SETS: Dict[str, TreeSet] = {
    "heldout": TreeSet(
        name="heldout",
        fixed_ns=FIXED_NS,
        timestamp_utc="2026-11-28T12:00:00Z",
        zip_timestamp="2026-11-28T12:00:00 (DOS, no timezone)",
        files=_round1_files,
        empty_dirs=("data/empty",),
        description=(
            "Deterministic held-out source tree frozen in section 4.1 of the #22 "
            "pre-registration; synthetic, no personal data."
        ),
        ascii_note=(
            " ASCII-only variant of amendment 2.2: the Vietnamese and Korean files are "
            "omitted for Compressed folder."
        ),
    ),
    "heldout2": TreeSet(
        name="heldout2",
        fixed_ns=1796817600000000000,  # 2026-12-09 12:00:00 UTC
        timestamp_utc="2026-12-09T12:00:00Z",
        zip_timestamp="2026-12-09T12:00:00 (DOS, no timezone)",
        files=_round2_files,
        empty_dirs=("media/blank",),
        description=(
            "Deterministic held-out source tree of #22 round 2 (#74), frozen in section 4.1 of "
            "docs/research/eval-002-round2-preregistration.md; synthetic, no personal data."
        ),
        ascii_note=(
            " ASCII-only variant (round-1 amendment 2.2): the Vietnamese and Korean files are "
            "omitted for Compressed folder."
        ),
    ),
    "heldout3": TreeSet(
        name="heldout3",
        # 2026-12-10 12:00:00.1234567 UTC: not a whole second, so the 0x000A nanosecond
        # signal is measurable (pre-registration of #78, section 3.1).
        fixed_ns=1796904000123456700,
        timestamp_utc="2026-12-10T12:00:00.1234567Z",
        zip_timestamp="2026-12-10T12:00:00 (DOS, no timezone)",
        files=_round3_files,
        empty_dirs=("assets/void",),
        description=(
            "Deterministic held-out source tree of #78, frozen in section 3.1 of "
            "docs/research/eval-002-b2-unicode-variant-preregistration.md; synthetic, no "
            "personal data."
        ),
        ascii_note=(
            " ASCII-only variant (round-1 amendment 2.2): the Vietnamese and Korean files are "
            "omitted for Compressed folder."
        ),
    ),
}


def tree_set_of(name: str) -> TreeSet:
    try:
        return TREE_SETS[name]
    except KeyError:
        raise ValueError(f"Unknown held-out tree set {name!r}") from None


def heldout_payloads(ascii_only: bool = False, tree_set: str = DEFAULT_SET) -> Dict[str, bytes]:
    """File payloads keyed by POSIX path relative to the output directory.

    ``ascii_only`` drops the Vietnamese and Korean files (pre-registration amendment 2.2): the
    tree for Compressed folder, whose zipfldr rejects names outside the OEM code page.
    """
    spec = tree_set_of(tree_set)
    payloads = {f"{spec.name}/{name}": data for name, data in spec.files().items()}
    if ascii_only:
        payloads = {name: data for name, data in payloads.items() if name.isascii()}
    return payloads


def heldout_directories(payloads: Dict[str, bytes], tree_set: str = DEFAULT_SET) -> Set[str]:
    spec = tree_set_of(tree_set)
    directories = {f"{spec.name}/{name}" for name in spec.empty_dirs}
    for name in payloads:
        directories.update(p.as_posix() for p in Path(name).parents if p != Path("."))
    return directories


def heldout_manifest(ascii_only: bool = False, tree_set: str = DEFAULT_SET) -> Dict[str, Any]:
    """Build the manifest in memory, with sorted inventory, sizes, SHA-256 and CRC-32."""
    spec = tree_set_of(tree_set)
    payloads = heldout_payloads(ascii_only, tree_set)
    directories = heldout_directories(payloads, tree_set)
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
        "set": spec.name,
        "tree": "ascii_only" if ascii_only else "full",
        "description": spec.description + (spec.ascii_note if ascii_only else ""),
        "timestamp_utc": spec.timestamp_utc,
        "timestamp_fields": ["atime", "mtime"],
        "timestamp_exclusions": ["creation_time", "change_time"],
        "zip_timestamp": spec.zip_timestamp,
        "entries": entries,
    }


def _set_times(path: Path, fixed_ns: int = FIXED_NS) -> None:
    os.utime(path, ns=(fixed_ns, fixed_ns))
    info = path.stat()
    if info.st_atime_ns != fixed_ns or info.st_mtime_ns != fixed_ns:
        raise ValueError(f"Filesystem did not retain exact atime/mtime: {path}")


def create_heldout_tree(
    target_dir: Path, ascii_only: bool = False, tree_set: str = DEFAULT_SET
) -> Dict[str, Any]:
    """Write the tree and its manifest; refuse unknown existing data before any write.

    Re-running restores owned files and timestamps; nothing is deleted. Reads or copies can
    change atime, so regenerate right before an experiment.
    """
    target = Path(os.path.abspath(target_dir))
    fixed_ns = tree_set_of(tree_set).fixed_ns
    payloads = heldout_payloads(ascii_only, tree_set)
    directories = heldout_directories(payloads, tree_set)
    manifest = heldout_manifest(ascii_only, tree_set)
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
        _set_times(target / name, fixed_ns)
    for name in sorted(directories, key=lambda value: value.count("/"), reverse=True):
        _set_times(target / name, fixed_ns)
    _set_times(target, fixed_ns)
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--ascii-only",
        action="store_true",
        help="omit the Vietnamese and Korean files (amendment 2.2, Compressed folder only)",
    )
    parser.add_argument(
        "--set",
        dest="tree_set",
        choices=sorted(TREE_SETS),
        default=DEFAULT_SET,
        help="tree set: heldout (round 1, default), heldout2 (round 2, #74) or heldout3 (#78)",
    )
    args = parser.parse_args()
    try:
        create_heldout_tree(args.output, ascii_only=args.ascii_only, tree_set=args.tree_set)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"Held-out tree generation failed: {exc}\n")
    print(f"Held-out source tree created at: {ascii(str(args.output))}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
