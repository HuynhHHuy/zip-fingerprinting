"""Runner, catalogue, retry and bundle checks for the held-out generator (PH7-EVAL-002/A3, #44).

Real archivers are not needed: ``python -m zipfile -c`` stands in for them through the adapter
table, so the tests exercise the runner, validation and catalogue code, not any tool's output.
"""

import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
import unicodedata
import zipfile

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "generate_heldout.py"
spec = importlib.util.spec_from_file_location("generate_heldout", SCRIPT)
gen = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = gen
spec.loader.exec_module(gen)

EVALUATOR = ROOT / "experiments" / "evaluate_classifier.py"
ev_spec = importlib.util.spec_from_file_location("evaluate_classifier", EVALUATOR)
ev = importlib.util.module_from_spec(ev_spec)
sys.modules[ev_spec.name] = ev  # dataclasses resolve string annotations via sys.modules
ev_spec.loader.exec_module(ev)

PYTHON = Path(sys.executable)


def fake_adapter(exe, archive, spec, variant):
    return [[str(exe), "-m", "zipfile", "-c", str(archive), *spec["inputs"]]]


def fake_info(tool, path, system):
    return {
        "id": tool,
        "application": gen.APPLICATIONS[tool],
        "executable": str(path),
        "executable_sha256": "0" * 64,
        "interaction": "CLI",
        "version": "fake 1.0",
        "commands": [],
    }


@pytest.fixture
def fake_zip(monkeypatch):
    monkeypatch.setitem(gen.ADAPTERS, "zip", fake_adapter)
    monkeypatch.setattr(gen, "_tool_info", fake_info)


def run_fake(data_dir, **kwargs):
    return gen.generate(data_dir, {"zip": PYTHON}, ["zip"], system="Linux", **kwargs)


def test_folder_and_contents_variants_validate_against_the_source_tree(tmp_path, fake_zip):
    report = run_fake(tmp_path)
    assert report["summary"] == {"generated": 2, "skipped": 0, "failed": 0}
    by_variant = {row["variant"]: row for row in report["samples"]}
    folder = {row["name"] for row in by_variant["folder"]["validation"]["files"]}
    contents = {row["name"] for row in by_variant["contents"]["validation"]["files"]}
    assert folder and all(name.startswith("heldout/") for name in folder)
    assert contents and not any(name.startswith("heldout/") for name in contents)
    assert {name[len("heldout/") :] for name in folder} == contents
    for sample in report["samples"]:
        archive = tmp_path / sample["path"]
        assert sample["sha256"] == gen.sha256(archive)
        assert sample["size_bytes"] == archive.stat().st_size
        assert sample["validation"]["passed"] is True
        assert sample["attempts"] == [
            {"attempt": 1, "status": "ran", "commands": sample["commands"]}
        ]


def test_nfc_names_and_crc_are_recorded(tmp_path, fake_zip):
    report = run_fake(tmp_path)
    files = report["samples"][0]["validation"]["files"]
    forms = {row["name_form"] for row in files}
    assert forms <= {"ascii", "NFC"} and "NFC" in forms
    assert all(len(row["crc32"]) == 8 for row in files)
    assert report["samples"][0]["validation"]["missing_directory_headers"] == []


def test_catalogue_is_schema_v1_and_loadable_by_the_evaluator(tmp_path, fake_zip):
    run_fake(tmp_path)
    catalogue = ev.load_catalogue(tmp_path / "metadata.json")
    assert catalogue["schema_version"] == 1
    (run,) = catalogue["runs"]
    assert run["set"] == "heldout" and run["metadata_path"].startswith("heldout/run-")
    for sample in run["samples"]:
        data, reason = ev.verify_artifact(tmp_path, sample)
        assert reason is None and data


def test_environment_records_host_details(tmp_path, fake_zip):
    environment = run_fake(tmp_path)["environment"]
    assert environment["os"] and environment["platform"] and environment["python"]
    assert "runner_image" in environment and "legacy_encoding" in environment
    if environment["os"] != "Windows":
        assert isinstance(environment["uid"], int) and isinstance(environment["gid"], int)


def test_missing_tool_is_skipped_with_a_reason(tmp_path, fake_zip):
    report = gen.generate(tmp_path, {}, ["zip", "compress"], system="Linux")
    assert report["summary"] == {"generated": 0, "skipped": 4, "failed": 0}
    reasons = {row["tool_id"]: row["reason"] for row in report["samples"]}
    assert reasons["zip"] == "Missing tool" and "GNOME" in reasons["compress"]
    assert gen.exit_code(report) == 2


def test_tool_outside_the_host_matrix_is_skipped(tmp_path, fake_zip):
    report = gen.generate(tmp_path, {"ditto": PYTHON}, ["ditto"], system="Linux")
    assert report["summary"]["skipped"] == 2
    assert "matrix" in report["samples"][0]["reason"]


def test_one_retry_after_an_operational_error_keeps_the_failed_attempt(
    tmp_path, fake_zip, monkeypatch
):
    calls = []

    def flaky(exe, archive, spec, variant):
        calls.append(variant)
        if len(calls) == 1:
            return [[str(exe), "-c", "import sys; sys.exit(3)"]]
        return fake_adapter(exe, archive, spec, variant)

    monkeypatch.setitem(gen.ADAPTERS, "zip", flaky)
    report = run_fake(tmp_path, variants=["folder"])
    (sample,) = report["samples"]
    assert sample["status"] == "generated"
    assert [a["status"] for a in sample["attempts"]] == ["operational_error", "ran"]
    assert sample["attempts"][0]["commands"][0]["returncode"] == 3
    assert "Native command failed" in sample["attempts"][0]["reason"]
    assert len(calls) == 2


def test_never_retries_more_than_once(tmp_path, fake_zip, monkeypatch):
    calls = []

    def broken(exe, archive, spec, variant):
        calls.append(1)
        return [[str(exe), "-c", "import sys; sys.exit(5)"]]

    monkeypatch.setitem(gen.ADAPTERS, "zip", broken)
    report = run_fake(tmp_path, variants=["folder"])
    (sample,) = report["samples"]
    assert sample["status"] == "failed" and len(sample["attempts"]) == 2 and len(calls) == 2
    assert gen.exit_code(report) == 1


def test_validation_failure_is_not_retried_and_is_not_generated(tmp_path, fake_zip, monkeypatch):
    calls = []

    def wrong_payload(exe, archive, spec, variant):
        calls.append(1)
        script = (
            "import sys, zipfile;"
            "z = zipfile.ZipFile(sys.argv[1], 'w'); z.writestr('heldout/report-2026.txt', b'x')"
        )
        return [[str(exe), "-c", script, str(archive)]]

    monkeypatch.setitem(gen.ADAPTERS, "zip", wrong_payload)
    report = run_fake(tmp_path, variants=["folder"])
    (sample,) = report["samples"]
    assert sample["status"] == "failed" and len(calls) == 1
    assert "sha256" not in sample


def test_validate_archive_rejects_bad_crc_and_unsafe_paths(tmp_path):
    payload = {"a.txt": b"hello"}
    good = tmp_path / "good.zip"
    with zipfile.ZipFile(good, "w") as archive:
        archive.writestr("a.txt", b"hello")
    assert gen.validate_archive(good, payload, [], "utf-8")["passed"] is True
    raw = bytearray(good.read_bytes())
    raw[raw.index(b"hello")] ^= 0xFF  # corrupt the stored payload, keep the CRC
    corrupt = tmp_path / "corrupt.zip"
    corrupt.write_bytes(bytes(raw))
    with pytest.raises((ValueError, zipfile.BadZipFile)):
        gen.validate_archive(corrupt, payload, [], "utf-8")
    slip = tmp_path / "slip.zip"
    with zipfile.ZipFile(slip, "w") as archive:
        archive.writestr("../evil.txt", b"hello")
    with pytest.raises(ValueError, match="Invalid archive path"):
        gen.validate_archive(slip, payload, [], "utf-8")


def test_validate_archive_records_nfd_and_macosx_entries(tmp_path):
    nfc = unicodedata.normalize("NFC", "문서.txt")
    nfd = unicodedata.normalize("NFD", nfc)
    path = tmp_path / "mac.zip"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr(nfd, b"x")
        archive.writestr("__MACOSX/._" + nfd, b"fork")
    result = gen.validate_archive(path, {nfc: b"x"}, [], "utf-8")
    assert result["name_forms"] == ["NFD"] and result["files"][0]["name"] == nfc
    assert result["macosx_entries"] == ["__MACOSX/._" + nfd]


def test_ditto_keeps_parent_only_for_the_folder_variant(tmp_path):
    spec = {"tree": tmp_path / "heldout", "inputs": []}
    folder = gen._ditto_adapter(Path("ditto"), tmp_path / "a.zip", spec, "folder")[0]
    contents = gen._ditto_adapter(Path("ditto"), tmp_path / "a.zip", spec, "contents")[0]
    assert folder[1:5] == ["-c", "-k", "--sequesterRsrc", "--keepParent"]
    assert contents[1:4] == ["-c", "-k", "--sequesterRsrc"] and "--keepParent" not in contents
    assert folder[-2:] == contents[-2:] == [str(tmp_path / "heldout"), str(tmp_path / "a.zip")]


def test_zip_and_cli_adapters_use_the_documented_commands(tmp_path):
    spec = {"inputs": ["heldout"], "cwd": tmp_path}
    archive = tmp_path / "a.zip"
    assert gen._zip_adapter(Path("zip"), archive, spec, "folder") == [
        ["zip", "-r", str(archive), "heldout"]
    ]
    seven = gen.ADAPTERS["7zip"](Path("7z"), archive, spec, "folder")[0]
    assert seven[:4] == ["7z", "a", "-tzip", "-y"] and seven[-1] == "heldout"
    rar = gen.ADAPTERS["winrar"](Path("WinRAR.exe"), archive, spec, "folder")[0]
    assert "-afzip" in rar
    band = gen.ADAPTERS["bandizip"](Path("bz.exe"), archive, spec, "folder")[0]
    assert band[1:3] == ["c", "-y"]


def test_contents_inputs_are_the_five_top_level_items(tmp_path):
    spec = gen._spec("contents", tmp_path)
    assert spec["inputs"] == sorted(
        [
            "report-2026.txt",
            "data",
            "archive",
            unicodedata.normalize("NFC", "ghi-chú-tiếng-Việt.txt"),
            unicodedata.normalize("NFC", "문서.txt"),
        ]
    )
    assert spec["cwd"] == tmp_path / "heldout"
    assert gen._spec("folder", tmp_path)["inputs"] == ["heldout"]


def test_held_out_runs_are_never_mixed_with_another_catalogue(tmp_path, fake_zip):
    (tmp_path / "metadata.json").write_text(
        json.dumps(
            {
                "schema_version": 1,
                "runs": [{"run_id": "run-dev", "samples": [], "metadata_path": "x/metadata.json"}],
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="mix"):
        run_fake(tmp_path)


def test_merge_combines_machines_and_verify_detects_tampering(tmp_path, fake_zip):
    first, second, bundle = tmp_path / "one", tmp_path / "two", tmp_path / "bundle"
    run_fake(first)
    run_fake(second)
    catalogue = gen.merge([first, second], bundle)
    assert len(catalogue["runs"]) == 2
    assert not list(bundle.rglob("source"))
    assert gen.verify(bundle) == []
    listed = (bundle / "SHA256SUMS.txt").read_text(encoding="utf-8").splitlines()
    assert any(line.endswith("  metadata.json") for line in listed)
    assert sum(line.endswith("sample.zip") for line in listed) == 4
    victim = next(bundle.rglob("sample.zip"))
    victim.write_bytes(victim.read_bytes() + b"tamper")
    problems = gen.verify(bundle)
    assert any("Checksum mismatch" in p for p in problems)
    assert any("Catalogue hash mismatch" in p for p in problems)


def test_merge_refuses_duplicates_dev_runs_and_bad_checksums(tmp_path, fake_zip):
    source = tmp_path / "src"
    run_fake(source)
    gen.merge([source], tmp_path / "out")
    with pytest.raises(ValueError, match="Duplicate run id"):
        gen.merge([source], tmp_path / "out")
    (artifact,) = [p for p in source.rglob("sample.zip") if "folder" in str(p)]
    artifact.write_bytes(b"corrupt")
    with pytest.raises(ValueError, match="Checksum mismatch before merge"):
        gen.merge([source], tmp_path / "other")
    dev = tmp_path / "dev"
    dev.mkdir()
    (dev / "metadata.json").write_text(
        json.dumps(
            {
                "schema_version": 1,
                "runs": [{"run_id": "run-dev", "samples": [], "metadata_path": "x/metadata.json"}],
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="Not a held-out run"):
        gen.merge([dev], tmp_path / "third")


def test_cli_requires_data_dir_and_reports_verify_status(tmp_path, fake_zip):
    missing = subprocess.run([sys.executable, str(SCRIPT), "run"], capture_output=True, text=True)
    assert missing.returncode == 2
    run_fake(tmp_path / "data")
    gen.merge([tmp_path / "data"], tmp_path / "bundle")
    ok = subprocess.run(
        [sys.executable, str(SCRIPT), "verify", str(tmp_path / "bundle")],
        capture_output=True,
        text=True,
    )
    assert ok.returncode == 0, ok.stderr
    shutil.rmtree(next((tmp_path / "bundle").rglob("zip-folder")))
    bad = subprocess.run(
        [sys.executable, str(SCRIPT), "verify", str(tmp_path / "bundle")],
        capture_output=True,
        text=True,
    )
    assert bad.returncode == 1 and "Missing file" in bad.stderr


def test_discover_tools_only_returns_files_of_the_requested_host(monkeypatch):
    monkeypatch.setattr(gen.shutil, "which", lambda name: str(PYTHON) if name == "zip" else None)
    assert gen.discover_tools("Linux") == {"zip": PYTHON.resolve()}
    assert "compress" not in gen.discover_tools("Linux")
    assert gen.discover_tools("Darwin") == {"zip": PYTHON.resolve()}


# --------------------------------------------------------------------------- manual (GUI) import


def manual_archive(path, variant, mutate=False):
    """Stand-in for an archive an operator made by hand with a GUI tool."""
    spec = gen._spec(variant, path.parent)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in sorted(spec["expected"].items()):
            archive.writestr(name, b"tampered" if mutate else data)
    return path


def screenshot(tmp_path, name="shot.png"):
    path = tmp_path / name
    path.write_bytes(b"\x89PNG\r\n\x1a\nscreenshot")
    return path


def import_fake(data_dir, archive, shots, **kwargs):
    options = {"tool_version": "WinZip 29.0 (declared)", "system": "Windows"}
    options.update(kwargs)
    return gen.import_manual(data_dir, "winzip", "folder", archive, shots, **options)


def test_manual_import_validates_and_records_gui_evidence(tmp_path):
    archive = manual_archive(tmp_path / "gui.zip", "folder")
    shot = screenshot(tmp_path)
    report = import_fake(tmp_path / "data", archive, [shot], note="Add to Zip, default options")
    assert report["summary"] == {"generated": 1, "skipped": 0, "failed": 0}
    (sample,) = report["samples"]
    assert sample["status"] == "generated" and sample["validation"]["passed"] is True
    assert sample["attempts"] == [{"attempt": 1, "status": "manual", "commands": []}]
    stored = tmp_path / "data" / sample["path"]
    assert stored.read_bytes() == archive.read_bytes()
    assert sample["sha256"] == gen.sha256(stored)
    assert sample["imported_from"] == {"name": "gui.zip", "sha256": gen.sha256(archive)}
    tool = report["tools"]["winzip"]
    assert tool["interaction"] == "GUI (manual)" and tool["version_source"] == "declared"
    assert tool["version"] == "WinZip 29.0 (declared)" and tool["application"] == "WinZip"
    (evidence,) = sample["screenshots"]
    assert evidence["sha256"] == gen.sha256(shot)
    assert (tmp_path / "data" / evidence["path"]).read_bytes() == shot.read_bytes()
    assert sample["note"] == "Add to Zip, default options"
    assert str(tmp_path) not in json.dumps(sample)  # no local paths of the operator's machine
    catalogue = ev.load_catalogue(tmp_path / "data" / "metadata.json")
    data, reason = ev.verify_artifact(tmp_path / "data", catalogue["runs"][0]["samples"][0])
    assert reason is None and data


def test_manual_import_keeps_a_failed_archive_as_evidence(tmp_path):
    archive = manual_archive(tmp_path / "gui.zip", "contents", mutate=True)
    report = gen.import_manual(
        tmp_path / "data",
        "compressed_folder",
        "contents",
        archive,
        [screenshot(tmp_path)],
        tool_version="Windows 11 (declared)",
        system="Windows",
    )
    (sample,) = report["samples"]
    assert sample["status"] == "failed" and sample["reason"].startswith("Unexpected")
    assert "sha256" not in sample
    assert (tmp_path / "data" / sample["path"]).is_file()
    assert gen.exit_code(report) == 1


def test_manual_import_requires_screenshot_host_matrix_and_known_variant(tmp_path):
    archive = manual_archive(tmp_path / "gui.zip", "folder")
    shot = screenshot(tmp_path)
    with pytest.raises(ValueError, match="screenshot"):
        import_fake(tmp_path / "a", archive, [])
    with pytest.raises(ValueError, match="matrix"):
        import_fake(tmp_path / "b", archive, [shot], system="Linux")
    with pytest.raises(ValueError, match="variant"):
        gen.import_manual(
            tmp_path / "c", "winzip", "other", archive, [shot], tool_version="x", system="Windows"
        )
    with pytest.raises(ValueError, match="version"):
        import_fake(tmp_path / "d", archive, [shot], tool_version=" ")
    assert not (tmp_path / "a").exists() and not (tmp_path / "b").exists()


def test_manual_import_refuses_to_mix_with_another_catalogue(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    (data / "metadata.json").write_text(
        json.dumps(
            {
                "schema_version": 1,
                "runs": [{"run_id": "run-dev", "samples": [], "metadata_path": "x/metadata.json"}],
            }
        ),
        encoding="utf-8",
    )
    archive = manual_archive(tmp_path / "gui.zip", "folder")
    with pytest.raises(ValueError, match="mix"):
        import_fake(data, archive, [screenshot(tmp_path)])


def test_manual_import_is_merged_and_verified_with_its_screenshots(tmp_path):
    archive = manual_archive(tmp_path / "gui.zip", "folder")
    import_fake(tmp_path / "data", archive, [screenshot(tmp_path)])
    gen.merge([tmp_path / "data"], tmp_path / "bundle")
    assert gen.verify(tmp_path / "bundle") == []
    listed = (tmp_path / "bundle" / "SHA256SUMS.txt").read_text(encoding="utf-8")
    assert "sample.zip" in listed and "screenshot-1.png" in listed


def test_cli_import_subcommand(tmp_path):
    archive = manual_archive(tmp_path / "gui.zip", "folder")
    result = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "import",
            "--data-dir",
            str(tmp_path / "data"),
            "--tool",
            "winzip",
            "--variant",
            "folder",
            "--archive",
            str(archive),
            "--screenshot",
            str(screenshot(tmp_path)),
            "--tool-version",
            "WinZip 29.0 (declared)",
        ],
        capture_output=True,
        text=True,
    )
    if gen.platform.system() == "Windows":
        assert result.returncode == 0, result.stderr
        assert "winzip folder generated" in result.stdout
    else:  # WinZip is outside the Linux/macOS matrix of section 4.2
        assert result.returncode == 1 and "matrix" in result.stderr
    missing = subprocess.run(
        [sys.executable, str(SCRIPT), "import", "--data-dir", str(tmp_path / "x")],
        capture_output=True,
        text=True,
    )
    assert missing.returncode == 2


# ------------------------------------------- amendment 2.2 (Compressed folder, ASCII tree, #44)
VIETNAMESE = unicodedata.normalize("NFC", "ghi-chú-tiếng-Việt.txt")
KOREAN = unicodedata.normalize("NFC", "문서.txt")


@pytest.fixture
def fake_shell(monkeypatch):
    monkeypatch.setitem(gen.ADAPTERS, "compressed_folder", fake_adapter)
    monkeypatch.setattr(gen, "_tool_info", fake_info)
    monkeypatch.setattr(gen, "_oem_code_page", lambda: 437)


def run_shell(data_dir, **kwargs):
    return gen.generate(
        data_dir, {"compressed_folder": PYTHON}, ["compressed_folder"], system="Windows", **kwargs
    )


def test_zipfldr_precheck_uses_the_oem_code_page():
    names = ["heldout/report-2026.txt", "heldout/" + VIETNAMESE, KOREAN, "ú.txt"]
    assert gen.zipfldr_rejected_names(names, 437) == ["heldout/" + VIETNAMESE, KOREAN]
    assert gen.zipfldr_rejected_names(names, 65001) == []
    assert gen.zipfldr_rejected_names(names, None) == []


def test_compressed_folder_uses_the_ascii_only_tree(tmp_path, fake_shell):
    report = run_shell(tmp_path)
    assert report["summary"] == {"generated": 2, "skipped": 0, "failed": 0}
    for sample in report["samples"]:
        assert sample["source_tree"] == "ascii_only"
        names = {row["name"] for row in sample["validation"]["files"]}
        assert names and all(name.isascii() for name in names)
    precheck = report["zipfldr_precheck"]
    assert precheck["oem_code_page"] == 437 and precheck["tree_used"] == "ascii_only"
    assert precheck["full_tree_rejected_names"] == sorted(
        ["heldout/" + VIETNAMESE, "heldout/" + KOREAN]
    )


def test_other_tools_keep_the_full_tree(tmp_path, fake_zip):
    report = run_fake(tmp_path, variants=["folder"])
    (sample,) = report["samples"]
    assert sample["source_tree"] == "full"
    assert "heldout/" + VIETNAMESE in {row["name"] for row in sample["validation"]["files"]}
    assert "zipfldr_precheck" not in report


def test_precheck_failure_never_calls_zipfldr_and_is_not_retried(tmp_path, fake_shell, monkeypatch):
    monkeypatch.setattr(gen, "ASCII_ONLY_TOOLS", frozenset())  # pretend the full tree is used
    report = run_shell(tmp_path, variants=["contents"])
    (sample,) = report["samples"]
    assert sample["status"] == "failed" and sample["attempts"] == []
    assert "OEM code page 437" in sample["reason"] and VIETNAMESE in sample["reason"]
    assert not (tmp_path / sample["path"]).exists()


def test_manual_compressed_folder_import_validates_against_the_ascii_tree(tmp_path):
    archive = tmp_path / "sendto.zip"
    spec = gen._spec("folder", tmp_path, ascii_only=True)
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in sorted(spec["expected"].items()):
            zf.writestr(name, data)
    report = gen.import_manual(
        tmp_path / "data",
        "compressed_folder",
        "folder",
        archive,
        [screenshot(tmp_path)],
        tool_version="Windows 11 (declared)",
        system="Windows",
    )
    (sample,) = report["samples"]
    assert sample["status"] == "generated" and sample["source_tree"] == "ascii_only"


# ------------------------------------------------------ round 2 (#74): tree set "heldout2"
BANG = unicodedata.normalize("NFC", "bảng-tóm-tắt.txt")
BAOGOSEO = unicodedata.normalize("NFC", "보고서.txt")
ROUND2_PREREGISTRATION = "docs/research/eval-002-round2-preregistration.md"


def test_heldout2_run_uses_its_own_tree_folder_and_preregistration(tmp_path, fake_zip):
    report = run_fake(tmp_path, tree_set="heldout2")
    assert report["summary"] == {"generated": 2, "skipped": 0, "failed": 0}
    assert report["set"] == "heldout2" and report["preregistration"] == ROUND2_PREREGISTRATION
    assert report["metadata_path"].startswith("heldout2/run-")
    by_variant = {row["variant"]: row for row in report["samples"]}
    folder = {row["name"] for row in by_variant["folder"]["validation"]["files"]}
    assert "heldout2/notes-2027.txt" in folder and f"heldout2/{BANG}" in folder
    contents = {row["name"] for row in by_variant["contents"]["validation"]["files"]}
    assert "notes-2027.txt" in contents and "nested/bundle.zip" in contents
    sample_dir = tmp_path / by_variant["folder"]["source_path"]
    manifest = json.loads((sample_dir / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["set"] == "heldout2"
    assert by_variant["folder"]["source_manifest_sha256"] == gen.sha256(
        sample_dir / "manifest.json"
    )
    (run,) = ev.load_catalogue(tmp_path / "metadata.json")["runs"]
    for sample in run["samples"]:
        data, reason = ev.verify_artifact(tmp_path, sample)
        assert reason is None and data


def test_round1_and_round2_runs_are_never_mixed(tmp_path, fake_zip):
    run_fake(tmp_path / "a")
    with pytest.raises(ValueError, match="mix"):
        run_fake(tmp_path / "a", tree_set="heldout2")
    run_fake(tmp_path / "b", tree_set="heldout2")
    with pytest.raises(ValueError, match="mix"):
        run_fake(tmp_path / "b")
    with pytest.raises(ValueError, match="Not a held-out run"):
        gen.merge([tmp_path / "a"], tmp_path / "bundle", tree_set="heldout2")
    catalogue = gen.merge([tmp_path / "b"], tmp_path / "bundle", tree_set="heldout2")
    assert [run["set"] for run in catalogue["runs"]] == ["heldout2"]
    assert gen.verify(tmp_path / "bundle") == []


def test_unknown_tree_set_is_refused_before_any_write(tmp_path, fake_zip):
    with pytest.raises(ValueError):
        run_fake(tmp_path / "data", tree_set="heldout4")
    assert not (tmp_path / "data").exists()


def test_heldout2_compressed_folder_uses_its_ascii_only_tree(tmp_path, fake_shell):
    report = run_shell(tmp_path, tree_set="heldout2")
    assert report["summary"] == {"generated": 2, "skipped": 0, "failed": 0}
    for sample in report["samples"]:
        assert sample["source_tree"] == "ascii_only"
        names = {row["name"] for row in sample["validation"]["files"]}
        assert names and all(name.isascii() for name in names)
    assert report["zipfldr_precheck"]["full_tree_rejected_names"] == sorted(
        ["heldout2/" + BANG, "heldout2/" + BAOGOSEO]
    )


def test_heldout2_manual_import_validates_against_the_heldout2_tree(tmp_path):
    archive = tmp_path / "gui.zip"
    spec = gen._spec("folder", tmp_path, tree_set="heldout2")
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in sorted(spec["expected"].items()):
            zf.writestr(name, data)
    report = import_fake(tmp_path / "data", archive, [screenshot(tmp_path)], tree_set="heldout2")
    (sample,) = report["samples"]
    assert sample["status"] == "generated", sample.get("reason")
    assert report["set"] == "heldout2" and sample["path"].startswith("heldout2/run-")
    round1 = manual_archive(tmp_path / "old.zip", "folder")
    failed = import_fake(tmp_path / "data", round1, [screenshot(tmp_path)], tree_set="heldout2")
    assert failed["samples"][0]["status"] == "failed"


def test_cli_set_flag_for_merge(tmp_path, fake_zip):
    run_fake(tmp_path / "data", tree_set="heldout2")
    result = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "merge",
            "--set",
            "heldout2",
            "--output",
            str(tmp_path / "bundle"),
            str(tmp_path / "data"),
        ],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    refused = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "merge",
            "--output",
            str(tmp_path / "x"),
            str(tmp_path / "data"),
        ],
        capture_output=True,
        text=True,
    )
    assert refused.returncode != 0 and "Not a held-out run" in refused.stderr


# ------------------------------------------------------------- #78: tree set "heldout3"
B2_PREREGISTRATION = "docs/research/eval-002-b2-unicode-variant-preregistration.md"


def test_heldout3_run_uses_its_tree_and_the_b2_preregistration(tmp_path, fake_zip):
    report = run_fake(tmp_path, tree_set="heldout3")
    assert report["summary"] == {"generated": 2, "skipped": 0, "failed": 0}
    assert report["set"] == "heldout3" and report["preregistration"] == B2_PREREGISTRATION
    assert report["metadata_path"].startswith("heldout3/run-")
    by_variant = {row["variant"]: row for row in report["samples"]}
    contents = {row["name"] for row in by_variant["contents"]["validation"]["files"]}
    assert "memo-2028.txt" in contents and "archive/pack.zip" in contents
