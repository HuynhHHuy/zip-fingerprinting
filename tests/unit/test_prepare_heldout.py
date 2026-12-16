"""Format, reproducibility and safety checks for the held-out source tree (PH7-EVAL-002/A3, #44).

The PNG is verified with the standard library only (signature and chunk CRCs), so no
dependency beyond the project's own is needed.
"""

import hashlib
import importlib.util
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import unicodedata
import zipfile
import zlib

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "prepare_heldout.py"
spec = importlib.util.spec_from_file_location("prepare_heldout", SCRIPT)
heldout = importlib.util.module_from_spec(spec)
spec.loader.exec_module(heldout)

FIXED_NS = 1795867200000000000  # 2026-11-28 12:00:00 UTC
VIETNAMESE = unicodedata.normalize("NFC", "ghi-chú-tiếng-Việt.txt")
KOREAN = unicodedata.normalize("NFC", "문서.txt")
TREE_PATHS = {
    "heldout",
    "heldout/report-2026.txt",
    "heldout/data",
    "heldout/data/table.csv",
    "heldout/data/photo.png",
    "heldout/data/empty",
    "heldout/archive",
    "heldout/archive/inner.zip",
    f"heldout/{VIETNAMESE}",
    f"heldout/{KOREAN}",
}


def snapshot(root):
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*") if p.is_file()}


def test_tree_matches_section_4_1(tmp_path):
    heldout.create_heldout_tree(tmp_path)
    found = {p.relative_to(tmp_path).as_posix() for p in (tmp_path / "heldout").rglob("*")}
    assert found | {"heldout"} == TREE_PATHS
    assert not list((tmp_path / "heldout/data/empty").iterdir())


def test_manifest_is_a_sibling_of_the_tree(tmp_path):
    heldout.create_heldout_tree(tmp_path)
    assert (tmp_path / "manifest.json").is_file()
    assert not (tmp_path / "heldout/manifest.json").exists()


def test_fixed_timestamps(tmp_path):
    heldout.create_heldout_tree(tmp_path)
    # Stat known paths before reading payloads or enumerating directories (atime).
    for path in [tmp_path, *(tmp_path / name for name in TREE_PATHS | {"manifest.json"})]:
        info = path.stat()
        assert info.st_mtime_ns == FIXED_NS, path
        assert info.st_atime_ns == FIXED_NS, path


def test_text_files_are_ascii_and_sized(tmp_path):
    heldout.create_heldout_tree(tmp_path)
    report = (tmp_path / "heldout/report-2026.txt").read_bytes()
    assert report.isascii() and 5500 <= len(report) <= 6500
    table = (tmp_path / "heldout/data/table.csv").read_bytes()
    assert table.isascii()
    lines = table.decode("ascii").splitlines()
    assert lines[0] == "id,site,value,note"
    assert all(line.count(",") == 3 for line in lines)


def test_photo_png_signature_chunk_crcs_and_size(tmp_path):
    heldout.create_heldout_tree(tmp_path)
    data = (tmp_path / "heldout/data/photo.png").read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    assert 19000 <= len(data) <= 22000
    offset, kinds, idat = 8, [], b""
    while offset < len(data):
        (length,) = struct.unpack_from(">I", data, offset)
        kind = data[offset + 4 : offset + 8]
        body = data[offset + 8 : offset + 8 + length]
        (crc,) = struct.unpack_from(">I", data, offset + 8 + length)
        assert crc == zlib.crc32(kind + body) & 0xFFFFFFFF, kind
        kinds.append(kind)
        if kind == b"IHDR":
            width, height, depth, color, compression, filtering, interlace = struct.unpack(
                ">IIBBBBB", body
            )
            assert (width, height, depth, color) == (141, 141, 8, 0)
            assert (compression, filtering, interlace) == (0, 0, 0)
        if kind == b"IDAT":
            idat += body
        offset += 12 + length
    assert offset == len(data)
    assert kinds == [b"IHDR", b"IDAT", b"IEND"]
    assert len(zlib.decompress(idat)) == (141 + 1) * 141
    # Noise: the file barely compresses.
    assert len(zlib.compress(data, 9)) >= 0.95 * len(data)


def test_inner_zip_is_valid_deflate_method_8(tmp_path):
    heldout.create_heldout_tree(tmp_path)
    with zipfile.ZipFile(tmp_path / "heldout/archive/inner.zip") as nested:
        assert nested.testzip() is None
        assert nested.namelist() == ["nested.txt"]
        info = nested.getinfo("nested.txt")
        assert info.compress_type == zipfile.ZIP_DEFLATED
        assert info.date_time == heldout.ZIP_TIME
        assert nested.read("nested.txt").startswith(b"Nested held-out ZIP fixture.")


def test_unicode_names_are_nfc_and_utf8(tmp_path):
    heldout.create_heldout_tree(tmp_path)
    names = set(os.listdir(tmp_path / "heldout"))
    assert {VIETNAMESE, KOREAN} <= names
    for name in names:
        assert name == unicodedata.normalize("NFC", name)
    assert (tmp_path / "heldout" / VIETNAMESE).read_text(encoding="utf-8").startswith("Tập")
    assert (tmp_path / "heldout" / KOREAN).read_text(encoding="utf-8").startswith("독립")


def test_manifest_matches_inventory_sizes_hashes_and_crc(tmp_path):
    manifest = heldout.create_heldout_tree(tmp_path)
    assert manifest == json.loads((tmp_path / "manifest.json").read_text(encoding="utf-8"))
    assert manifest == heldout.heldout_manifest()
    entries = manifest["entries"]
    assert [entry["path"] for entry in entries] == sorted(entry["path"] for entry in entries)
    assert {entry["path"] for entry in entries} == TREE_PATHS
    for entry in entries:
        path = tmp_path / entry["path"]
        assert entry["type"] == ("directory" if path.is_dir() else "file")
        if path.is_file():
            payload = path.read_bytes()
            assert entry["size"] == len(payload)
            assert entry["sha256"] == hashlib.sha256(payload).hexdigest()
            assert entry["crc32"] == f"{zlib.crc32(payload) & 0xFFFFFFFF:08x}"


def test_independent_runs_and_reruns_are_identical(tmp_path):
    first, second = tmp_path / "one", tmp_path / "two"
    heldout.create_heldout_tree(first)
    before = snapshot(first)
    heldout.create_heldout_tree(second)
    assert snapshot(second) == before
    (first / "heldout/data/table.csv").write_bytes(b"changed")
    heldout.create_heldout_tree(first)
    assert snapshot(first) == before


def test_unrelated_files_are_refused_before_any_write(tmp_path):
    heldout.create_heldout_tree(tmp_path)
    sentinel = tmp_path / "heldout/keep-me.txt"
    sentinel.write_bytes(b"user data")
    before = snapshot(tmp_path)
    with pytest.raises(ValueError, match="Unexpected"):
        heldout.create_heldout_tree(tmp_path)
    assert snapshot(tmp_path) == before


def test_link_targets_are_refused_without_touching_destination(tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    target = tmp_path / "corpus"
    target.mkdir()
    try:
        (target / "heldout").symlink_to(outside, target_is_directory=True)
    except OSError:
        if os.name != "nt":
            raise
        # Directory junctions do not require Windows symlink privileges.
        result = subprocess.run(
            ["cmd", "/c", "mklink", "/J", str(target / "heldout"), str(outside)],
            capture_output=True,
            text=True,
        )
        assert result.returncode == 0, result.stderr
    with pytest.raises(ValueError, match="link|reparse"):
        heldout.create_heldout_tree(target)
    assert list(outside.iterdir()) == []


def test_cli_requires_output_and_ignores_working_directory(tmp_path):
    missing = subprocess.run([sys.executable, str(SCRIPT)], capture_output=True, text=True)
    assert missing.returncode == 2
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--output", str(tmp_path / "output")],
        cwd=tmp_path,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    assert (tmp_path / "output/manifest.json").is_file()
    assert (tmp_path / "output/heldout/report-2026.txt").is_file()


# ------------------------------------------------------ amendment 2.2 (ASCII-only tree, #44)


def test_ascii_only_tree_drops_exactly_the_two_non_ascii_files(tmp_path):
    full, ascii_only = heldout.heldout_payloads(), heldout.heldout_payloads(ascii_only=True)
    assert set(full) - set(ascii_only) == {f"heldout/{VIETNAMESE}", f"heldout/{KOREAN}"}
    assert all(name.isascii() for name in ascii_only)
    assert all(ascii_only[name] == full[name] for name in ascii_only)
    heldout.create_heldout_tree(tmp_path, ascii_only=True)
    found = {p.relative_to(tmp_path).as_posix() for p in (tmp_path / "heldout").rglob("*")}
    assert found | {"heldout"} == TREE_PATHS - {f"heldout/{VIETNAMESE}", f"heldout/{KOREAN}"}
    for path in [tmp_path / "heldout", *(tmp_path / "heldout").rglob("*")]:
        assert path.stat().st_mtime_ns == FIXED_NS


def test_manifest_names_the_tree_it_describes(tmp_path):
    assert heldout.heldout_manifest()["tree"] == "full"
    manifest = heldout.create_heldout_tree(tmp_path, ascii_only=True)
    assert manifest == heldout.heldout_manifest(ascii_only=True)
    assert manifest["tree"] == "ascii_only" and "amendment 2" in manifest["description"].lower()
    assert all(entry["path"].isascii() for entry in manifest["entries"])


def test_cli_ascii_only_flag(tmp_path):
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--output", str(tmp_path / "out"), "--ascii-only"],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    manifest = json.loads((tmp_path / "out/manifest.json").read_text(encoding="utf-8"))
    assert manifest["tree"] == "ascii_only"


# ------------------------------------------------------ round 2 (#74): tree "heldout2"

ROUND1_MANIFEST_SHA256 = {
    # source_manifest_sha256 recorded by every round-1 run (bundle 2026-11-30)
    False: "63164dfa72dbe6b082121351587ed66a93dcc3de801d86dd9e6f60eef774348a",
    True: "b331b9dfd4587330a314665c6801d9e94b46b1617ad6952ac670fd71bdb229df",
}
FIXED_NS_2 = 1796817600000000000  # 2026-12-09 12:00:00 UTC
BANG = unicodedata.normalize("NFC", "bảng-tóm-tắt.txt")
BAOGOSEO = unicodedata.normalize("NFC", "보고서.txt")
TREE2_PATHS = {
    "heldout2",
    "heldout2/notes-2027.txt",
    "heldout2/media",
    "heldout2/media/values.tsv",
    "heldout2/media/chart.png",
    "heldout2/media/blank",
    "heldout2/nested",
    "heldout2/nested/bundle.zip",
    f"heldout2/{BANG}",
    f"heldout2/{BAOGOSEO}",
}


@pytest.mark.parametrize("ascii_only", [False, True])
def test_round1_tree_bytes_are_unchanged(tmp_path, ascii_only):
    heldout.create_heldout_tree(tmp_path, ascii_only=ascii_only)
    digest = hashlib.sha256((tmp_path / "manifest.json").read_bytes()).hexdigest()
    assert digest == ROUND1_MANIFEST_SHA256[ascii_only]


def test_heldout2_tree_matches_round2_section_4_1(tmp_path):
    manifest = heldout.create_heldout_tree(tmp_path, tree_set="heldout2")
    # Stat known paths before enumerating directories or reading payloads (atime).
    for path in [tmp_path, *(tmp_path / name for name in TREE2_PATHS | {"manifest.json"})]:
        info = path.stat()
        assert (info.st_mtime_ns, info.st_atime_ns) == (FIXED_NS_2, FIXED_NS_2), path
    found = {p.relative_to(tmp_path).as_posix() for p in (tmp_path / "heldout2").rglob("*")}
    assert found | {"heldout2"} == TREE2_PATHS
    assert not list((tmp_path / "heldout2/media/blank").iterdir())
    assert not (tmp_path / "heldout").exists()
    assert manifest["set"] == "heldout2" and manifest["tree"] == "full"
    assert manifest == heldout.heldout_manifest(tree_set="heldout2")
    assert "eval-002-round2-preregistration" in manifest["description"]


def test_heldout2_shares_no_name_or_payload_with_round1():
    one = heldout.heldout_payloads()
    two = heldout.heldout_payloads(tree_set="heldout2")
    names = lambda payloads: {Path(n).name for n in payloads}  # noqa: E731
    assert not names(one) & names(two)
    assert not {hashlib.sha256(d).digest() for d in one.values()} & {
        hashlib.sha256(d).digest() for d in two.values()
    }


def test_heldout2_payload_shapes(tmp_path):
    heldout.create_heldout_tree(tmp_path, tree_set="heldout2")
    root = tmp_path / "heldout2"
    notes = (root / "notes-2027.txt").read_bytes()
    assert notes.isascii() and 4500 <= len(notes) <= 5500
    values = (root / "media/values.tsv").read_bytes().decode("ascii").splitlines()
    assert values[0].count("\t") >= 2 and all(
        v.count("\t") == values[0].count("\t") for v in values
    )
    chart = (root / "media/chart.png").read_bytes()
    assert chart[:8] == b"\x89PNG\r\n\x1a\n" and 19000 <= len(chart) <= 22000
    assert len(zlib.compress(chart, 9)) >= 0.95 * len(chart)
    with zipfile.ZipFile(root / "nested/bundle.zip") as nested:
        assert nested.testzip() is None
        (info,) = nested.infolist()
        assert info.compress_type == zipfile.ZIP_DEFLATED
        assert info.date_time == (2026, 12, 9, 12, 0, 0)
    for name in (BANG, BAOGOSEO):
        assert name in os.listdir(root)
        assert (root / name).read_text(encoding="utf-8").strip()


def test_heldout2_ascii_only_and_reruns(tmp_path):
    full = heldout.heldout_payloads(tree_set="heldout2")
    ascii_only = heldout.heldout_payloads(ascii_only=True, tree_set="heldout2")
    assert set(full) - set(ascii_only) == {f"heldout2/{BANG}", f"heldout2/{BAOGOSEO}"}
    first = heldout.create_heldout_tree(tmp_path / "a", ascii_only=True, tree_set="heldout2")
    again = heldout.create_heldout_tree(tmp_path / "a", ascii_only=True, tree_set="heldout2")
    other = heldout.create_heldout_tree(tmp_path / "b", ascii_only=True, tree_set="heldout2")
    assert first == again == other and first["tree"] == "ascii_only"
    assert snapshot(tmp_path / "a") == snapshot(tmp_path / "b")


def test_unknown_tree_set_is_refused(tmp_path):
    with pytest.raises(ValueError):
        heldout.heldout_payloads(tree_set="heldout4")
    with pytest.raises(ValueError):
        heldout.create_heldout_tree(tmp_path, tree_set="heldout4")
    assert not list(tmp_path.iterdir())


def test_cli_set_flag(tmp_path):
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--output", str(tmp_path / "out"), "--set", "heldout2"],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    manifest = json.loads((tmp_path / "out/manifest.json").read_text(encoding="utf-8"))
    assert manifest["set"] == "heldout2"
    assert (tmp_path / "out/heldout2/notes-2027.txt").is_file()


# ------------------------------------------------------------- #78: tree set "heldout3"
TAB = chr(9)
PNG_MAGIC = bytes([0x89]) + b"PNG" + bytes([13, 10, 26, 10])
FIXED_NS_3 = 1796904000123456700  # 2026-12-10 12:00:00.1234567 UTC, pre-registration 3.1
GHI_CHU = unicodedata.normalize("NFC", "ghi-chú-kiểm-tra.txt")
MEMO_KR = unicodedata.normalize("NFC", "검증-메모.txt")
TREE3_PATHS = {
    "heldout3",
    "heldout3/memo-2028.txt",
    "heldout3/assets",
    "heldout3/assets/ledger.tsv",
    "heldout3/assets/plot.png",
    "heldout3/assets/void",
    "heldout3/archive",
    "heldout3/archive/pack.zip",
    f"heldout3/{GHI_CHU}",
    f"heldout3/{MEMO_KR}",
}


def test_heldout3_mtime_is_not_a_whole_second():
    assert FIXED_NS_3 % 100 == 0  # NTFS keeps 100 ns ticks
    assert (FIXED_NS_3 // 100) % 10_000 != 0  # full-precision tools give "fffffff"
    assert heldout.tree_set_of("heldout3").fixed_ns == FIXED_NS_3


def test_heldout3_tree_matches_section_3_1(tmp_path):
    manifest = heldout.create_heldout_tree(tmp_path, tree_set="heldout3")
    for path in [tmp_path, *(tmp_path / name for name in TREE3_PATHS | {"manifest.json"})]:
        info = path.stat()
        assert (info.st_mtime_ns, info.st_atime_ns) == (FIXED_NS_3, FIXED_NS_3), path
    found = {p.relative_to(tmp_path).as_posix() for p in (tmp_path / "heldout3").rglob("*")}
    assert found | {"heldout3"} == TREE3_PATHS
    assert not list((tmp_path / "heldout3/assets/void").iterdir())
    assert manifest["set"] == "heldout3" and manifest["tree"] == "full"
    assert manifest["timestamp_utc"] == "2026-12-10T12:00:00.1234567Z"
    assert "eval-002-b2-unicode-variant-preregistration" in manifest["description"]


def test_heldout3_shares_no_name_or_payload_with_earlier_rounds():
    three = heldout.heldout_payloads(tree_set="heldout3")
    names = lambda payloads: {Path(n).name for n in payloads}  # noqa: E731
    digests = lambda payloads: {hashlib.sha256(d).digest() for d in payloads.values()}  # noqa
    for earlier in ("heldout", "heldout2"):
        other = heldout.heldout_payloads(tree_set=earlier)
        assert not names(three) & names(other)
        assert not digests(three) & digests(other)


def test_heldout3_payload_shapes(tmp_path):
    heldout.create_heldout_tree(tmp_path, tree_set="heldout3")
    root = tmp_path / "heldout3"
    memo = (root / "memo-2028.txt").read_bytes()
    assert memo.isascii() and 4500 <= len(memo) <= 5500
    ledger = (root / "assets/ledger.tsv").read_bytes().decode("ascii").splitlines()
    assert ledger[0].count(TAB) >= 2 and all(
        v.count(TAB) == ledger[0].count(TAB) for v in ledger
    )
    plot = (root / "assets/plot.png").read_bytes()
    assert plot[:8] == PNG_MAGIC and 19000 <= len(plot) <= 22000
    with zipfile.ZipFile(root / "archive/pack.zip") as nested:
        assert nested.testzip() is None
        (info,) = nested.infolist()
        assert info.compress_type == zipfile.ZIP_DEFLATED
        assert info.date_time == (2026, 12, 10, 12, 0, 0)
    for name in (GHI_CHU, MEMO_KR):
        assert name in os.listdir(root)
        assert (root / name).read_text(encoding="utf-8").strip()


def test_heldout3_ascii_only_drops_the_two_non_ascii_files():
    full = heldout.heldout_payloads(tree_set="heldout3")
    ascii_only = heldout.heldout_payloads(ascii_only=True, tree_set="heldout3")
    assert set(full) - set(ascii_only) == {f"heldout3/{GHI_CHU}", f"heldout3/{MEMO_KR}"}
