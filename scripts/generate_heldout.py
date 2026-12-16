"""Generate, bundle and verify the held-out ZIP samples (PH7-EVAL-002/A3, #44).

Implements the tool matrix of section 4.2 of
``docs/research/eval-002-heldout-preregistration.md`` for the host it runs on, writing a
schema-v1 catalogue that ``experiments/evaluate_classifier.py`` can read. Nothing runs on
import, and ``--data-dir`` is required so the dev-set catalogue in ``data/`` is never touched.

Subcommands::

    run     --data-dir D [--tool T]... [--variant V]... [--executable TOOL=PATH]...
    import  --data-dir D --tool T --variant V --archive ZIP --screenshot PNG... --tool-version S
                                     record one archive made by hand with a GUI tool
    merge   --output OUT SRC...      combine runs from several machines, write SHA256SUMS.txt
    verify  DIR                      recheck SHA256SUMS.txt and catalogue hashes

Rules of section 4.3: one run per cell and variant, one retry only after an operational error
(the failed attempt stays in the metadata), a missing tool is ``skipped`` with a reason, and a
sample counts only when payload and CRC match the source tree.

The official held-out set must only be generated after #43 is merged and the pre-registration
is frozen.
"""

import argparse
import base64
from datetime import datetime, timezone
import hashlib
import json
import locale
import os
from pathlib import Path, PurePosixPath
import platform
import shutil
import subprocess
import sys
import tempfile
import time
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple
import unicodedata
import zipfile
import zlib

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from generate_ground_truth import (  # noqa: E402
    _atomic_json,
    _catalogue,
    _check_path,
    _entry_name,
    _powershell,
    _quote_ps,
)
from prepare_heldout import (  # noqa: E402
    DEFAULT_SET,
    MANIFEST,
    TREE_SETS,
    create_heldout_tree,
    heldout_directories,
    heldout_manifest,
    heldout_payloads,
    tree_set_of,
)
from simulate_modifications import (  # noqa: E402
    archive_command,
    discover_tools as discover_windows_tools,
    run_command,
    sha256,
    tool_version,
)

PREREGISTRATION = "docs/research/eval-002-heldout-preregistration.md"
SET_NAME = DEFAULT_SET
# Each tree set is its own held-out set with its own pre-registration (#74 round 2, #78).
PREREGISTRATIONS = {
    "heldout": PREREGISTRATION,
    "heldout2": "docs/research/eval-002-round2-preregistration.md",
    "heldout3": "docs/research/eval-002-b2-unicode-variant-preregistration.md",
}
CHECKSUMS = "SHA256SUMS.txt"
VARIANTS = ("folder", "contents")
RETRY_LIMIT = 1
EMPTY_ZIP = b"PK\x05\x06" + b"\x00" * 18
ADD_ENTRY_SCRIPT = ROOT / "scripts" / "add_zip_entry_shell.ps1"

# Application labels follow zip_fingerprint.rules where a profile exists. ``ditto`` and
# PowerShell are out-of-catalog in the paper rules and keep their own labels.
APPLICATIONS = {
    "7zip": "7-Zip",
    "winrar": "WinRAR",
    "bandizip": "Bandizip",
    "winzip": "WinZip",
    "compressed_folder": "Compressed folder",
    "powershell": "PowerShell Compress-Archive",
    "powershell7": "PowerShell Compress-Archive",
    "zip": "zip",
    "compress": "Compress",
    "ditto": "ditto",
}
# Pre-registration amendment 2.2: zipfldr rejects the Vietnamese and Korean names of the 4.1
# tree, so Compressed folder (scripted and GUI) uses the tree without those two files.
ASCII_ONLY_TOOLS = frozenset({"compressed_folder"})
INTERACTION = {"compressed_folder": "shell CopyHere (zipfldr)", "compress": "GUI (not scripted)"}
HOST_TOOLS = {
    "Windows": (
        "7zip",
        "winrar",
        "bandizip",
        "winzip",
        "compressed_folder",
        "powershell",
        "powershell7",
    ),
    "Linux": ("zip", "7zip", "compress"),
    "Darwin": ("zip", "ditto"),
}
# Executables looked up on PATH; Windows archivers come from simulate_modifications.
HOST_BINARIES: Dict[str, Dict[str, Sequence[str]]] = {
    "Windows": {"powershell": ("powershell.exe",), "powershell7": ("pwsh", "pwsh.exe")},
    "Linux": {"zip": ("zip",), "7zip": ("7zz", "7z", "7za")},
    "Darwin": {"zip": ("zip",), "ditto": ("ditto",)},
}
LIMITATIONS = [
    "Held-out set of the #22 pre-registration; run each catalogue through the evaluator once.",
    "CLI/shell invocation is not GUI equivalence; PowerShell is not 'Compressed folder'.",
    "Tools on one host are not fully independent evidence.",
    "CI runners are not user machines: UID/GID and locale may differ.",
    "Creation/change times are uncontrolled; only atime/mtime of the source are fixed.",
]

Adapter = Callable[[Path, Path, Dict[str, Any], str], List[List[str]]]


# --------------------------------------------------------------------------- adapters


def _cli_adapter(tool: str) -> Adapter:
    def build(exe: Path, archive: Path, spec: Dict[str, Any], variant: str) -> List[List[str]]:
        return [archive_command(tool, exe, archive, spec["inputs"])]

    return build


def _zip_adapter(exe: Path, archive: Path, spec: Dict[str, Any], variant: str) -> List[List[str]]:
    return [[str(exe), "-r", str(archive), *spec["inputs"]]]


def _ditto_adapter(exe: Path, archive: Path, spec: Dict[str, Any], variant: str) -> List[List[str]]:
    # folder keeps the parent directory entry, contents packs only what is inside it.
    flags = ["-c", "-k", "--sequesterRsrc"]
    if variant == "folder":
        flags.append("--keepParent")
    return [[str(exe), *flags, str(spec["tree"]), str(archive)]]


def _powershell_adapter(
    exe: Path, archive: Path, spec: Dict[str, Any], variant: str
) -> List[List[str]]:
    inputs = ",".join(_quote_ps(value) for value in spec["inputs"])
    script = (
        "$ErrorActionPreference='Stop'; Compress-Archive -LiteralPath @("
        + inputs
        + ") -DestinationPath "
        + _quote_ps(str(archive))
        + " -CompressionLevel Optimal"
    )
    return [_powershell(exe, script)]


def _compressed_folder_adapter(
    exe: Path, archive: Path, spec: Dict[str, Any], variant: str
) -> List[List[str]]:
    shell = shutil.which("powershell.exe") or "powershell.exe"
    return [
        [
            shell,
            "-NoProfile",
            "-NonInteractive",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(ADD_ENTRY_SCRIPT),
            "-Archive",
            str(archive),
            "-Source",
            str(spec["cwd"] / item),
        ]
        for item in spec["inputs"]
    ]


ADAPTERS: Dict[str, Adapter] = {
    "7zip": _cli_adapter("7zip"),
    "winrar": _cli_adapter("winrar"),
    "bandizip": _cli_adapter("bandizip"),
    "winzip": _cli_adapter("winzip"),
    "compressed_folder": _compressed_folder_adapter,
    "powershell": _powershell_adapter,
    "powershell7": _powershell_adapter,
    "zip": _zip_adapter,
    "ditto": _ditto_adapter,
}


# --------------------------------------------------------------------------- discovery


def _which(names: Sequence[str]) -> Optional[Path]:
    for name in names:
        found = shutil.which(name)
        if found:
            return Path(found).resolve()
    return None


def discover_tools(system: Optional[str] = None) -> Dict[str, Path]:
    """Find the section 4.2 tools of one host. ``compress`` (GNOME Files) is never scripted."""
    system = system or platform.system()
    tools: Dict[str, Path] = {}
    if system == "Windows":
        for key, path in discover_windows_tools().items():
            if key == "explorer":
                tools["compressed_folder"] = path
            elif key in APPLICATIONS:
                tools[key] = path
    for key, names in HOST_BINARIES.get(system, {}).items():
        found = _which(names)
        if found:
            tools[key] = found
    return tools


def _probe(args: List[str]) -> str:
    result = subprocess.run(
        args, capture_output=True, text=True, errors="replace", timeout=15, check=False
    )
    return (result.stdout + result.stderr).strip()


def _first_line(text: str, needle: str) -> Optional[str]:
    for line in text.splitlines():
        if needle in line:
            return line.strip()
    return None


def _tool_info(tool: str, path: Path, system: str) -> Dict[str, Any]:
    commands: List[Dict[str, Any]] = []
    info: Dict[str, Any] = {
        "id": tool,
        "application": APPLICATIONS[tool],
        "executable": str(path),
        "interaction": INTERACTION.get(tool, "CLI"),
        "commands": commands,
    }
    try:
        info["executable_sha256"] = sha256(path)
        if tool in ("powershell", "powershell7"):
            script = (
                "$ErrorActionPreference='Stop';"
                "@{powershell_version=$PSVersionTable.PSVersion.ToString();"
                "archive_module_version=(Get-Command Compress-Archive -ErrorAction Stop)"
                ".Module.Version.ToString()} | ConvertTo-Json -Compress"
            )
            run_command(_powershell(path, script), ROOT, commands)
            versions = json.loads(commands[-1]["stdout"])
            info["powershell_version"] = versions["powershell_version"]
            info["archive_module_version"] = versions["archive_module_version"]
            info["version_probe_script"] = script
            info["version"] = (
                f"PowerShell {versions['powershell_version']} / "
                f"Archive {versions['archive_module_version']}"
            )
        elif tool == "compressed_folder":
            info["version"] = f"Windows {platform.version()} (zipfldr.dll)"
        elif system == "Windows":
            info["version"] = tool_version(path)
        elif tool == "zip":
            line = _first_line(_probe([str(path), "-v"]), "Zip ")
            if line is None:
                raise ValueError("Cannot read zip version")
            info["version"] = line
        elif tool == "7zip":
            line = _first_line(_probe([str(path)]), "7-Zip")
            if line is None:
                raise ValueError("Cannot read 7-Zip version")
            info["version"] = line
        elif tool == "ditto":
            product = _probe(["sw_vers", "-productVersion"])
            info["version"] = f"macOS {product} (system tool without own version)"
        else:
            raise ValueError(f"No version probe for {tool}")
        if not info.get("version"):
            raise ValueError("Empty tool version")
    except (OSError, ValueError, KeyError, RuntimeError, subprocess.TimeoutExpired) as exc:
        info["version_error"] = str(exc)
    return info


def _read_os_release() -> Dict[str, str]:
    try:
        text = Path("/etc/os-release").read_text(encoding="utf-8")
    except OSError:
        return {}
    values: Dict[str, str] = {}
    for line in text.splitlines():
        if "=" in line and not line.startswith("#"):
            key, _, value = line.partition("=")
            values[key] = value.strip().strip('"')
    return values


def _environment() -> Dict[str, Any]:
    system = platform.system()
    offset = datetime.now().astimezone().utcoffset()
    environment: Dict[str, Any] = {
        "os": system,
        "os_version": platform.version(),
        "release": platform.release(),
        "platform": platform.platform(),
        "machine": platform.machine(),
        "python": platform.python_version(),
        "timezone_names": list(time.tzname),
        "utc_offset_seconds": int(offset.total_seconds()) if offset is not None else 0,
        "preferred_encoding": locale.getpreferredencoding(False),
        "runner_image": {
            key: os.environ[key]
            for key in ("ImageOS", "ImageVersion", "RUNNER_OS", "RUNNER_ARCH")
            if key in os.environ
        },
        "legacy_encoding": "utf-8",
    }
    if system == "Windows":
        import ctypes

        windll = getattr(ctypes, "windll", None)
        acp = int(windll.kernel32.GetACP()) if windll is not None else None
        environment["os_label"] = "Windows"
        environment["ansi_code_page"] = acp
        environment["oem_code_page"] = _oem_code_page()
        environment["legacy_encoding"] = f"cp{acp}" if acp and acp != 65001 else "utf-8"
    else:
        getuid, getgid = getattr(os, "getuid", None), getattr(os, "getgid", None)
        if getuid is not None and getgid is not None:
            environment["uid"], environment["gid"] = getuid(), getgid()
    if system == "Linux":
        release = _read_os_release()
        environment["os_release"] = {
            key: release.get(key) for key in ("ID", "VERSION_ID", "PRETTY_NAME")
        }
        environment["os_label"] = "Ubuntu" if release.get("ID") == "ubuntu" else None
    if system == "Darwin":
        values = {}
        try:
            for line in _probe(["sw_vers"]).splitlines():
                key, _, value = line.partition(":")
                values[key.strip()] = value.strip()
        except (OSError, subprocess.TimeoutExpired):
            pass
        environment["sw_vers"] = values
        environment["os_label"] = "macOS"
    return environment


# --------------------------------------------------------------------------- validation


def _name_form(name: str) -> str:
    if name.isascii():
        return "ascii"
    if name == unicodedata.normalize("NFC", name):
        return "NFC"
    if name == unicodedata.normalize("NFD", name):
        return "NFD"
    return "mixed"


def validate_archive(
    path: Path, expected: Dict[str, bytes], directories: List[str], legacy_encoding: str
) -> Dict[str, Any]:
    """Check CRC and payload of every entry against the source tree, without extracting.

    Names are compared in NFC so a macOS NFD result is recorded (``name_form``), not hidden.
    ``__MACOSX/`` entries added by macOS tools are reported separately, never silently dropped.
    """
    expected_crc = {name: zlib.crc32(data) & 0xFFFFFFFF for name, data in expected.items()}
    files: List[Dict[str, Any]] = []
    observed_directories: List[str] = []
    macosx_entries: List[str] = []
    seen = set()
    with zipfile.ZipFile(path) as archive:
        for info in archive.infolist():
            raw_name, encoding = _entry_name(info, legacy_encoding)
            name = raw_name.replace("\\", "/")
            parts = name.rstrip("/").split("/")
            if not name or any(p in ("", ".", "..") or ":" in p or "\x00" in p for p in parts):
                raise ValueError(f"Invalid archive path: {name!r}")
            if parts[0] == "__MACOSX":
                macosx_entries.append(name)
                continue
            form = _name_form(name.rstrip("/"))
            canonical = unicodedata.normalize("NFC", name.rstrip("/"))
            if canonical in seen:
                raise ValueError(f"Duplicate archive name: {name!r}")
            seen.add(canonical)
            if info.is_dir():
                if canonical not in directories:
                    raise ValueError(f"Unexpected directory inventory: {name!r}")
                if archive.read(info) != b"":
                    raise ValueError("Nonempty directory payload")
                observed_directories.append(canonical)
                continue
            if canonical not in expected:
                raise ValueError(f"Unexpected file inventory: {name!r}")
            data = archive.read(info)  # zipfile verifies the stored CRC-32 while reading
            if info.CRC != expected_crc[canonical]:
                raise ValueError(f"Unexpected CRC-32: {name!r}")
            if data != expected[canonical]:
                raise ValueError(f"Unexpected payload: {name!r}")
            files.append(
                {
                    "name": canonical,
                    "name_encoding": encoding,
                    "name_form": form,
                    "flag_bits": info.flag_bits,
                    "compress_type": info.compress_type,
                    "crc32": f"{info.CRC:08x}",
                    "size": info.file_size,
                    "sha256": hashlib.sha256(data).hexdigest(),
                }
            )
    if {row["name"] for row in files} != set(expected):
        raise ValueError("Incomplete file inventory")
    return {
        "passed": True,
        "files": files,
        "name_forms": sorted({row["name_form"] for row in files}),
        "directory_headers": sorted(observed_directories),
        "missing_directory_headers": sorted(set(directories) - set(observed_directories)),
        "macosx_entries": macosx_entries,
    }


# --------------------------------------------------------------------------- generation


def _oem_code_page() -> Optional[int]:
    """OEM code page of this Windows host; ``None`` elsewhere."""
    import ctypes

    windll = getattr(ctypes, "windll", None)
    return int(windll.kernel32.GetOEMCP()) if windll is not None else None


def zipfldr_rejected_names(names: Sequence[str], oem_code_page: Optional[int]) -> List[str]:
    """Names zipfldr refuses: those the OEM code page cannot encode (amendment 2.2).

    Observed on Windows 11 with OEM code page 437: ASCII names are added, the Vietnamese and
    Korean names fail with "characters that cannot be used in a compressed folder". With a
    UTF-8 (65001) or unknown code page nothing is predicted to fail.
    """
    if oem_code_page is None or oem_code_page == 65001:
        return []
    try:
        codecs_name = f"cp{oem_code_page}"
        "".encode(codecs_name)
    except LookupError:
        return []
    rejected = []
    for name in names:
        try:
            name.encode(codecs_name)
        except UnicodeEncodeError:
            rejected.append(name)
    return rejected


def _spec(
    variant: str, source: Path, ascii_only: bool = False, tree_set: str = SET_NAME
) -> Dict[str, Any]:
    root = tree_set_of(tree_set).name
    payloads = heldout_payloads(ascii_only, tree_set)
    directories = sorted(heldout_directories(payloads, tree_set))
    if variant == "folder":
        return {
            "cwd": source,
            "tree": source / root,
            "inputs": [root],
            "expected": dict(payloads),
            "directories": directories,
        }
    prefix = root + "/"
    top = sorted(
        {name[len(prefix) :].split("/")[0] for name in [*payloads, *directories] if name != root}
    )
    return {
        "cwd": source / root,
        "tree": source / root,
        "inputs": top,
        "expected": {name[len(prefix) :]: data for name, data in payloads.items()},
        "directories": [name[len(prefix) :] for name in directories if name != root],
    }


def _fresh_source(
    source: Path, ascii_only: bool = False, tree_set: str = SET_NAME
) -> Dict[str, Any]:
    """Create the tree, verify it independently, then restore times changed by the reads."""
    baseline = heldout_manifest(ascii_only, tree_set)
    manifest = create_heldout_tree(source, ascii_only=ascii_only, tree_set=tree_set)
    if manifest != baseline:
        raise ValueError("Source manifest differs from the deterministic baseline")
    payloads = heldout_payloads(ascii_only, tree_set)
    for entry in manifest["entries"]:
        if entry["type"] == "file":
            data = (source / entry["path"]).read_bytes()
            if (
                hashlib.sha256(data).hexdigest() != entry["sha256"]
                or data != payloads[entry["path"]]
            ):
                raise ValueError(f"Source checksum mismatch: {entry['path']}")
    create_heldout_tree(source, ascii_only=ascii_only, tree_set=tree_set)
    times = []
    for name in sorted(payloads):
        info = (source / name).stat()
        times.append({"path": name, "mtime_ns": info.st_mtime_ns, "atime_ns": info.st_atime_ns})
    return {"manifest_sha256": sha256(source / MANIFEST), "times": times}


def _invoke(
    tool: str,
    executable: Path,
    spec: Dict[str, Any],
    archive: Path,
    variant: str,
    commands: List[Dict[str, Any]],
) -> None:
    if tool == "compressed_folder":
        archive.write_bytes(EMPTY_ZIP)
    for argv in ADAPTERS[tool](executable, archive, spec, variant):
        try:
            run_command(argv, spec["cwd"], commands)
        finally:
            if "-EncodedCommand" in argv and commands:
                commands[-1]["script"] = base64.b64decode(argv[-1]).decode("utf-16-le")
    if not archive.is_file():
        raise RuntimeError("Archiver produced no archive")


def _skip_reason(tool: str, system: str, path: Optional[Path]) -> str:
    if tool not in HOST_TOOLS.get(system, ()):
        return f"Tool is not part of the {system} matrix of section 4.2"
    if tool == "compress":
        return "GNOME Files has no scriptable CLI; needs a desktop session and a manual run"
    return "Missing tool"


def _run_sample(
    record: Dict[str, Any],
    tool: str,
    path: Path,
    info: Dict[str, Any],
    variant: str,
    sample_dir: Path,
    data_dir: Path,
    legacy_encoding: str,
    oem_code_page: Optional[int] = None,
    tree_set: str = SET_NAME,
) -> None:
    source = sample_dir / "source"
    archive = sample_dir / "sample.zip"
    ascii_only = tool in ASCII_ONLY_TOOLS
    record["path"] = archive.relative_to(data_dir).as_posix()
    record["source_path"] = source.relative_to(data_dir).as_posix()
    record["source_tree"] = "ascii_only" if ascii_only else "full"
    attempts: List[Dict[str, Any]] = []
    spec: Dict[str, Any] = _spec(variant, source, ascii_only, tree_set)
    if tool == "compressed_folder":
        # zipfldr shows a modal error for names outside the OEM code page; fail first instead.
        rejected = zipfldr_rejected_names(
            sorted([*spec["expected"], *spec["directories"]]), oem_code_page
        )
        if rejected:
            record.update(
                attempts=[],
                status="failed",
                reason=(
                    f"zipfldr pre-check: names outside OEM code page {oem_code_page}: "
                    + ", ".join(rejected)
                ),
            )
            return
    for number in range(1, RETRY_LIMIT + 2):
        commands: List[Dict[str, Any]] = []
        try:
            if archive.exists():
                archive.unlink()
            prepared = _fresh_source(source, ascii_only, tree_set)
            spec = _spec(variant, source, ascii_only, tree_set)
            record["source_manifest_sha256"] = prepared["manifest_sha256"]
            record["source_times"] = prepared["times"]
            _invoke(tool, path, spec, archive, variant, commands)
        except (OSError, RuntimeError) as exc:
            attempts.append(
                {
                    "attempt": number,
                    "status": "operational_error",
                    "reason": str(exc),
                    "commands": commands,
                }
            )
            continue
        attempts.append({"attempt": number, "status": "ran", "commands": commands})
        break
    record["attempts"] = attempts
    record["commands"] = attempts[-1]["commands"]
    if attempts[-1]["status"] != "ran":
        record.update(status="failed", reason=attempts[-1]["reason"])
        return
    try:
        record["validation"] = validate_archive(
            archive, spec["expected"], spec["directories"], legacy_encoding
        )
        for name, data in heldout_payloads(ascii_only, tree_set).items():
            if (source / name).read_bytes() != data:
                raise ValueError("Archiver modified the source payload")
        record.update(status="generated", sha256=sha256(archive), size_bytes=archive.stat().st_size)
    except (
        OSError,
        ValueError,
        zipfile.BadZipFile,
        zlib.error,
        EOFError,
        NotImplementedError,
    ) as exc:
        record.update(status="failed", reason=str(exc))


def generate(
    data_dir: Path,
    tools: Dict[str, Path],
    selected_tools: Optional[List[str]] = None,
    variants: Optional[List[str]] = None,
    system: Optional[str] = None,
    tree_set: str = SET_NAME,
) -> Dict[str, Any]:
    """Append one native run to a schema-v1 catalogue that only holds runs of ``tree_set``."""
    tree_set_of(tree_set)
    system = system or platform.system()
    default_tools = list(HOST_TOOLS.get(system, ()))
    selected = list(dict.fromkeys(selected_tools if selected_tools is not None else default_tools))
    chosen = list(dict.fromkeys(variants if variants is not None else VARIANTS))
    if (
        not selected
        or not chosen
        or set(selected) - APPLICATIONS.keys()
        or set(chosen) - set(VARIANTS)
    ):
        raise ValueError("Unknown or empty tool/variant selection")
    data_dir = Path(os.path.abspath(data_dir))
    catalogue, run_dir, report = _open_run(data_dir, tree_set)
    environment = report["environment"]
    oem_code_page = _oem_code_page() if system == "Windows" else None
    if "compressed_folder" in selected and system == "Windows":
        full = heldout_payloads(tree_set=tree_set)
        report["zipfldr_precheck"] = {
            "oem_code_page": oem_code_page,
            "full_tree_rejected_names": zipfldr_rejected_names(
                sorted([*full, *heldout_directories(full, tree_set)]), oem_code_page
            ),
            "tree_used": "ascii_only" if "compressed_folder" in ASCII_ONLY_TOOLS else "full",
            "note": "Pre-registration amendment 2.2; the full tree is never sent to zipfldr.",
        }
    for tool in selected:
        path = tools.get(tool)
        info = _tool_info(tool, path, system) if path else None
        if info:
            report["tools"][tool] = info
        for variant in chosen:
            record: Dict[str, Any] = {
                "sample_id": f"{run_dir.name}_{tool}_{variant}",
                "tool_id": tool,
                "variant": variant,
                "commands": [],
                "started_utc": datetime.now(timezone.utc).isoformat(),
            }
            report["samples"].append(record)
            if path is None or tool not in HOST_TOOLS.get(system, ()):
                record.update(status="skipped", reason=_skip_reason(tool, system, path))
            elif info is None or "version_error" in info:
                record.update(status="failed", reason="Cannot establish tool version", tool=info)
            else:
                record["tool"] = info
                _run_sample(
                    record,
                    tool,
                    path,
                    info,
                    variant,
                    run_dir / f"{tool}-{variant}",
                    data_dir,
                    environment["legacy_encoding"],
                    oem_code_page,
                    tree_set,
                )
            record["finished_utc"] = datetime.now(timezone.utc).isoformat()
    return _close_run(data_dir, catalogue, run_dir, report)


def _open_run(
    data_dir: Path, tree_set: str = SET_NAME
) -> Tuple[Dict[str, Any], Path, Dict[str, Any]]:
    """Load a catalogue holding only runs of ``tree_set`` and start a new run directory."""
    tree_set_of(tree_set)
    catalogue_path = data_dir / "metadata.json"
    output = data_dir / tree_set
    _check_path(data_dir, True)
    _check_path(output, True)
    _check_path(catalogue_path, False)
    catalogue = _catalogue(catalogue_path)
    if any(run.get("set") != tree_set for run in catalogue["runs"]):
        raise ValueError(f"Refusing to mix {tree_set} runs with another catalogue")
    output.mkdir(parents=True, exist_ok=True)
    run_dir = Path(tempfile.mkdtemp(prefix="run-", dir=output))
    report: Dict[str, Any] = {
        "schema_version": 1,
        "set": tree_set,
        "preregistration": PREREGISTRATIONS[tree_set],
        "run_id": run_dir.name,
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "environment": _environment(),
        "metadata_path": (run_dir / "metadata.json").relative_to(data_dir).as_posix(),
        "tools": {},
        "samples": [],
        "limitations": LIMITATIONS,
    }
    return catalogue, run_dir, report


def _close_run(
    data_dir: Path, catalogue: Dict[str, Any], run_dir: Path, report: Dict[str, Any]
) -> Dict[str, Any]:
    report["summary"] = {
        state: sum(row["status"] == state for row in report["samples"])
        for state in ("generated", "skipped", "failed")
    }
    _atomic_json(run_dir / "metadata.json", report)
    catalogue["runs"].append(report)
    _atomic_json(data_dir / "metadata.json", catalogue)
    return report


def import_manual(
    data_dir: Path,
    tool: str,
    variant: str,
    archive: Path,
    screenshots: Sequence[Path],
    tool_version: str,
    executable: Optional[Path] = None,
    note: Optional[str] = None,
    system: Optional[str] = None,
    tree_set: str = SET_NAME,
) -> Dict[str, Any]:
    """Record one archive an operator made by hand with a GUI tool (section 4.2).

    Used where the matrix allows a GUI run: WinZip without a CLI, the one "Send to ->
    Compressed folder" comparison and GNOME Files Compress. The operator first builds the tree
    with ``prepare_heldout.py``, archives it once with the tool, then imports the result with
    at least one screenshot of the dialog. The archive is validated exactly like a scripted
    sample; a failed archive is kept as evidence and is not re-imported (section 4.3).
    Only file names, never the operator's local paths, enter the catalogue.
    """
    system = system or platform.system()
    if tool not in APPLICATIONS or tool not in HOST_TOOLS.get(system, ()):
        raise ValueError(f"Tool {tool!r} is not part of the {system} matrix of section 4.2")
    if variant not in VARIANTS:
        raise ValueError(f"Unknown variant {variant!r}")
    if not tool_version or not tool_version.strip():
        raise ValueError("A tool version read from the GUI (About dialog) is required")
    if not screenshots:
        raise ValueError("At least one screenshot of the GUI run is required")
    archive = Path(archive)
    for path in (archive, *screenshots, *([executable] if executable else [])):
        if not Path(path).is_file():
            raise ValueError(f"Not a file: {Path(path).name}")
    tree_set_of(tree_set)
    data_dir = Path(os.path.abspath(data_dir))
    catalogue, run_dir, report = _open_run(data_dir, tree_set)
    info: Dict[str, Any] = {
        "id": tool,
        "application": APPLICATIONS[tool],
        "interaction": "GUI (manual)",
        "version": tool_version.strip(),
        "version_source": "declared",
        "commands": [],
    }
    if executable is not None:
        info["executable_name"] = Path(executable).name
        info["executable_sha256"] = sha256(Path(executable))
    report["tools"][tool] = info
    sample_dir = run_dir / f"{tool}-{variant}"
    sample_dir.mkdir()
    stored = sample_dir / "sample.zip"
    shutil.copyfile(archive, stored)
    evidence = []
    for number, shot in enumerate(screenshots, start=1):
        target = sample_dir / f"screenshot-{number}{Path(shot).suffix.lower()}"
        shutil.copyfile(shot, target)
        evidence.append(
            {
                "path": target.relative_to(data_dir).as_posix(),
                "name": Path(shot).name,
                "sha256": sha256(target),
            }
        )
    record: Dict[str, Any] = {
        "sample_id": f"{run_dir.name}_{tool}_{variant}",
        "tool_id": tool,
        "variant": variant,
        "tool": info,
        "path": stored.relative_to(data_dir).as_posix(),
        "imported_from": {"name": archive.name, "sha256": sha256(archive)},
        "screenshots": evidence,
        "attempts": [{"attempt": 1, "status": "manual", "commands": []}],
        "commands": [],
        "started_utc": datetime.now(timezone.utc).isoformat(),
    }
    if note:
        record["note"] = note
    report["samples"].append(record)
    ascii_only = tool in ASCII_ONLY_TOOLS
    record["source_tree"] = "ascii_only" if ascii_only else "full"
    spec = _spec(variant, run_dir, ascii_only, tree_set)
    try:
        record["validation"] = validate_archive(
            stored, spec["expected"], spec["directories"], report["environment"]["legacy_encoding"]
        )
        record.update(status="generated", sha256=sha256(stored), size_bytes=stored.stat().st_size)
    except (
        OSError,
        ValueError,
        zipfile.BadZipFile,
        zlib.error,
        EOFError,
        NotImplementedError,
    ) as exc:
        record.update(status="failed", reason=str(exc))
    record["finished_utc"] = datetime.now(timezone.utc).isoformat()
    return _close_run(data_dir, catalogue, run_dir, report)


def exit_code(report: Dict[str, Any]) -> int:
    if report["summary"]["failed"]:
        return 1
    return 0 if report["summary"]["generated"] else 2


# --------------------------------------------------------------------------- bundle


def _safe_relative(value: Any) -> PurePosixPath:
    pure = PurePosixPath(str(value).replace("\\", "/"))
    if not str(value) or pure.is_absolute() or ".." in pure.parts or ":" in "".join(pure.parts):
        raise ValueError(f"Unsafe catalogue path: {value!r}")
    return pure


def write_checksums(directory: Path) -> int:
    """Write ``SHA256SUMS.txt`` (sha256sum text format) for every file except itself."""
    lines = []
    for path in sorted(p for p in directory.rglob("*") if p.is_file() and p.name != CHECKSUMS):
        lines.append(f"{sha256(path)}  {path.relative_to(directory).as_posix()}\n")
    (directory / CHECKSUMS).write_text("".join(lines), encoding="utf-8", newline="\n")
    return len(lines)


def merge(sources: List[Path], output: Path, tree_set: str = SET_NAME) -> Dict[str, Any]:
    """Combine runs of ``tree_set`` from several machines; hashes are checked before and after."""
    tree_set_of(tree_set)
    output = Path(os.path.abspath(output))
    catalogue_path = output / "metadata.json"
    _check_path(output, True)
    _check_path(catalogue_path, False)
    catalogue = _catalogue(catalogue_path)
    if any(run.get("set") != tree_set for run in catalogue["runs"]):
        raise ValueError(f"Refusing to mix {tree_set} runs with another catalogue")
    seen = {run["run_id"] for run in catalogue["runs"]}
    output.mkdir(parents=True, exist_ok=True)
    for source in sources:
        source = Path(os.path.abspath(source))
        for run in _catalogue(source / "metadata.json")["runs"]:
            if run.get("set") != tree_set:
                raise ValueError(f"Not a held-out run of set {tree_set}: {run['run_id']}")
            if run["run_id"] in seen:
                raise ValueError(f"Duplicate run id: {run['run_id']}")
            run_rel = _safe_relative(run["metadata_path"]).parent
            for sample in run["samples"]:
                if sample.get("status") != "generated":
                    continue
                artifact = source / _safe_relative(sample["path"])
                if not artifact.is_file() or sha256(artifact) != sample.get("sha256"):
                    raise ValueError(f"Checksum mismatch before merge: {sample['sample_id']}")
            destination = output / run_rel
            if destination.exists():
                raise ValueError(f"Destination exists: {destination}")
            # Source trees are reproducible from prepare_heldout.py and are not bundled.
            shutil.copytree(source / run_rel, destination, ignore=shutil.ignore_patterns("source"))
            for sample in run["samples"]:
                if sample.get("status") == "generated":
                    artifact = output / _safe_relative(sample["path"])
                    if sha256(artifact) != sample["sha256"]:
                        raise ValueError(f"Checksum mismatch after merge: {sample['sample_id']}")
            catalogue["runs"].append(run)
            seen.add(run["run_id"])
    _atomic_json(catalogue_path, catalogue)
    write_checksums(output)
    return catalogue


def verify(directory: Path) -> List[str]:
    """Return a list of problems; empty means ``SHA256SUMS.txt`` and the catalogue agree."""
    directory = Path(os.path.abspath(directory))
    problems: List[str] = []
    sums = directory / CHECKSUMS
    if not sums.is_file():
        return [f"Missing {CHECKSUMS}"]
    listed = set()
    for line in sums.read_text(encoding="utf-8").splitlines():
        digest, _, relative = line.partition("  ")
        listed.add(relative)
        try:
            artifact = directory / _safe_relative(relative)
            if not artifact.is_file():
                problems.append(f"Missing file: {relative}")
            elif sha256(artifact) != digest:
                problems.append(f"Checksum mismatch: {relative}")
        except ValueError as exc:
            problems.append(str(exc))
    catalogue = _catalogue(directory / "metadata.json")
    for run in catalogue["runs"]:
        for sample in run["samples"]:
            if sample.get("status") != "generated":
                continue
            relative = str(sample["path"])
            if relative not in listed:
                problems.append(f"Not listed in {CHECKSUMS}: {relative}")
            artifact = directory / _safe_relative(relative)
            if not artifact.is_file() or sha256(artifact) != sample.get("sha256"):
                problems.append(f"Catalogue hash mismatch: {sample['sample_id']}")
    return problems


# --------------------------------------------------------------------------- CLI


def _parse_executables(parser: argparse.ArgumentParser, values: List[str]) -> Dict[str, Path]:
    overrides: Dict[str, Path] = {}
    for value in values:
        tool, _, location = value.partition("=")
        if tool not in APPLICATIONS or not Path(location).is_file():
            parser.error(f"Invalid --executable {value!r}; expected TOOL=PATH to an existing file")
        overrides[tool] = Path(location).resolve()
    return overrides


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run", help="generate samples with the tools of this host")
    run.add_argument("--data-dir", type=Path, required=True)
    run.add_argument("--tool", choices=list(APPLICATIONS), action="append")
    run.add_argument("--variant", choices=VARIANTS, action="append")
    run.add_argument("--executable", action="append", default=[], metavar="TOOL=PATH")
    manual = commands.add_parser("import", help="record one archive made by hand with a GUI")
    manual.add_argument("--data-dir", type=Path, required=True)
    manual.add_argument("--tool", choices=list(APPLICATIONS), required=True)
    manual.add_argument("--variant", choices=VARIANTS, required=True)
    manual.add_argument("--archive", type=Path, required=True)
    manual.add_argument("--screenshot", type=Path, action="append", required=True)
    manual.add_argument("--tool-version", required=True, help="as shown in the About dialog")
    manual.add_argument("--executable", type=Path, help="GUI executable, hashed only")
    manual.add_argument("--note", help="what was clicked, e.g. 'Add to Zip, default options'")
    combine = commands.add_parser("merge", help="combine runs and write SHA256SUMS.txt")
    combine.add_argument("--output", type=Path, required=True)
    combine.add_argument("sources", type=Path, nargs="+")
    check = commands.add_parser("verify", help="recheck a bundle")
    check.add_argument("directory", type=Path)
    for sub in (run, manual, combine):
        sub.add_argument(
            "--set",
            dest="tree_set",
            choices=sorted(TREE_SETS),
            default=SET_NAME,
            help="held-out tree set: heldout (round 1, default), heldout2 (#74), heldout3 (#78)",
        )
    args = parser.parse_args(argv)
    try:
        if args.command == "run":
            tools = discover_tools()
            tools.update(_parse_executables(parser, args.executable))
            report = generate(args.data_dir, tools, args.tool, args.variant, tree_set=args.tree_set)
            for sample in report["samples"]:
                print(sample["tool_id"], sample["variant"], sample["status"])
            print("Summary:", json.dumps(report["summary"]))
            print("Metadata:", ascii(str(args.data_dir / report["metadata_path"])))
            return exit_code(report)
        if args.command == "import":
            report = import_manual(
                args.data_dir,
                args.tool,
                args.variant,
                args.archive,
                args.screenshot,
                args.tool_version,
                executable=args.executable,
                note=args.note,
                tree_set=args.tree_set,
            )
            (sample,) = report["samples"]
            print(sample["tool_id"], sample["variant"], sample["status"], sample.get("reason", ""))
            print("Metadata:", ascii(str(args.data_dir / report["metadata_path"])))
            return exit_code(report)
        if args.command == "merge":
            catalogue = merge(args.sources, args.output, args.tree_set)
            print(
                "Runs:", len(catalogue["runs"]), "Checksums:", ascii(str(args.output / CHECKSUMS))
            )
            return 0
        problems = verify(args.directory)
        for problem in problems:
            print(problem, file=sys.stderr)
        return 1 if problems else 0
    except (OSError, ValueError) as exc:
        parser.exit(1, f"Held-out {args.command} failed: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
