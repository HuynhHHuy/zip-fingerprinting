"""Automated OOXML corpus generator (PH8-OOXML-001b, #47).

Generates .docx and .xlsx samples from neutral sources in data/ooxml_corpus/sources/
using MS Word/Excel COM automation, LibreOffice headless conversion, python-docx, and
openpyxl. Records ooxml-corpus/v1 metadata atomically and verifies docProps sanitization.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import platform
import secrets
import shutil
import subprocess
import sys
import tempfile
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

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

SOURCES_DIR = ROOT / "data" / "ooxml_corpus" / "sources"
CORPUS_JPG = ROOT / "scripts" / "fixtures" / "corpus.jpg"
ALL_TOOLS = (
    "ms_word",
    "ms_excel",
    "libreoffice_writer",
    "libreoffice_calc",
    "python_docx",
    "openpyxl",
)
TOOL_META: Dict[str, Tuple[str, str]] = {
    "ms_word": ("Microsoft Word", "docx"),
    "ms_excel": ("Microsoft Excel", "xlsx"),
    "libreoffice_writer": ("LibreOffice Writer", "docx"),
    "libreoffice_calc": ("LibreOffice Calc", "xlsx"),
    "python_docx": ("python-docx", "docx"),
    "openpyxl": ("openpyxl", "xlsx"),
}


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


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


def _os_info() -> Dict[str, str]:
    return {"name": platform.system() or "Unknown", "version": platform.version() or "Unknown"}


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


def _prefer_console_soffice(path: str) -> str:
    """On Windows, use ``soffice.com`` (console wrapper) next to ``soffice.exe``.

    ``soffice.exe`` is a GUI-subsystem launcher: it writes nothing to stdout and
    ``--version`` can hang, while ``soffice.com`` waits for the child and pipes output.
    """
    candidate = Path(path)
    if platform.system() == "Windows" and candidate.name.lower() == "soffice.exe":
        console = candidate.with_name("soffice.com")
        if console.is_file():
            return str(console)
    return path


def _find_soffice(override: Optional[str]) -> Optional[str]:
    if override:
        return _prefer_console_soffice(override) if Path(override).is_file() else None
    found = shutil.which("soffice") or shutil.which("libreoffice")
    if found:
        return _prefer_console_soffice(found)
    for candidate in (
        r"C:\Program Files\LibreOffice\program\soffice.exe",
        r"C:\Program Files (x86)\LibreOffice\program\soffice.exe",
    ):
        if Path(candidate).is_file():
            return _prefer_console_soffice(candidate)
    return None


def _run_libreoffice(
    tool_id: str,
    sample_index: int,
    out_file: Path,
    soffice_override: Optional[str],
) -> Dict[str, Any]:
    soffice = _find_soffice(soffice_override)
    if not soffice:
        return {
            "status": "skipped",
            "version": "unavailable",
            "argv": ["soffice", "--headless"],
            "reason": "LibreOffice (soffice) executable not found.",
        }

    try:
        ver_proc = subprocess.run(
            [soffice, "--version"], capture_output=True, text=True, timeout=30, check=False
        )
    except subprocess.TimeoutExpired:
        return {
            "status": "failed",
            "version": "unknown",
            "argv": [soffice, "--version"],
            "reason": "soffice --version timed out after 30 seconds.",
        }
    version = (ver_proc.stdout or ver_proc.stderr).strip() or "unknown"
    is_docx = tool_id == "libreoffice_writer"
    src_file = SOURCES_DIR / ("document.fodt" if is_docx else "workbook.fods")
    target_ext = "docx" if is_docx else "xlsx"

    with tempfile.TemporaryDirectory(prefix="lo-ooxml-") as tmp_dir:
        tmp_path = Path(tmp_dir)
        profile_uri = (tmp_path / "profile").resolve().as_uri()
        staged_src = tmp_path / f"sample_{sample_index:02d}{src_file.suffix}"
        staged_text = src_file.read_text(encoding="utf-8").replace(
            "Báo cáo thử nghiệm dấu vân tay tài liệu OOXML",
            f"Báo cáo thử nghiệm dấu vân tay tài liệu OOXML #{sample_index:02d}",
            1,
        )
        if not is_docx:
            staged_text = staged_text.replace(
                "Dòng dữ liệu 1", f"Dòng dữ liệu 1 (mẫu {sample_index:02d})", 1
            )
        staged_src.write_text(staged_text, encoding="utf-8")

        argv = [
            soffice,
            "--headless",
            f"-env:UserInstallation={profile_uri}",
            "--convert-to",
            target_ext,
            "--outdir",
            str(tmp_path),
            str(staged_src),
        ]
        try:
            proc = subprocess.run(argv, capture_output=True, text=True, timeout=120, check=False)
        except subprocess.TimeoutExpired:
            return {
                "status": "failed",
                "version": version,
                "argv": argv,
                "reason": "soffice --convert-to timed out after 120 seconds.",
            }
        produced = tmp_path / f"sample_{sample_index:02d}.{target_ext}"
        if proc.returncode != 0 or not produced.is_file():
            return {
                "status": "failed",
                "version": version,
                "argv": argv,
                "stdout": proc.stdout,
                "stderr": proc.stderr,
                "reason": f"soffice failed with exit code {proc.returncode}.",
            }
        out_file.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(produced, out_file)
        return {
            "status": "generated",
            "version": version,
            "argv": argv,
            "stdout": proc.stdout,
            "stderr": proc.stderr,
        }


def _run_ms_office_com(tool_id: str, sample_index: int, out_file: Path) -> Dict[str, Any]:
    if platform.system() != "Windows":
        return {
            "status": "skipped",
            "version": "unavailable",
            "argv": ["powershell", "-NoProfile"],
            "reason": "MS Office COM automation is only supported on Windows.",
        }
    is_word = tool_id == "ms_word"
    prog_id = "Word.Application" if is_word else "Excel.Application"
    out_file.parent.mkdir(parents=True, exist_ok=True)
    out_abs = out_file.resolve()
    img_abs = CORPUS_JPG.resolve()

    if is_word:
        ps_script = (
            "$ErrorActionPreference='Stop';$app=$null;$doc=$null;"
            "try {"
            f"$app = New-Object -ComObject {prog_id};"
            f"$app.Visible = $false; $app.DisplayAlerts = 0; $app.UserName = '{NEUTRAL_AUTHOR}';"
            "Write-Output $app.Version;"
            "$doc = $app.Documents.Add();"
            f'$doc.Content.Text = "Báo cáo thử nghiệm OOXML #{sample_index:02d}`r`n'
            'Tiếng Việt NFC: ă, â, đ, ê, ô, ơ, ư.`r`n";'
            "$rng = $doc.Paragraphs.Add().Range;"
            "$tbl = $doc.Tables.Add($rng, 3, 3);"
            "$tbl.Cell(1,1).Range.Text='Thành phần';"
            "$tbl.Cell(1,2).Range.Text='Định dạng';"
            "$tbl.Cell(1,3).Range.Text='Ghi chú';"
            "$tbl.Cell(2,1).Range.Text='Văn bản';"
            "$tbl.Cell(2,2).Range.Text='Tiếng Việt NFC';"
            f"$tbl.Cell(2,3).Range.Text='Mẫu {sample_index:02d}';"
            "$tbl.Cell(3,1).Range.Text='Bảng dữ liệu';"
            "$tbl.Cell(3,2).Range.Text='3x3';"
            "$tbl.Cell(3,3).Range.Text='OOXML';"
            f"if (Test-Path '{img_abs}') {{ "
            f"$doc.InlineShapes.AddPicture('{img_abs}') | Out-Null }};"
            "$doc.RemoveDocumentInformation(8);"
            f"$doc.SaveAs2('{out_abs}', 16);"
            "} finally {"
            "if ($doc) { $doc.Close($false) }; if ($app) { $app.Quit() }"
            "}"
        )
    else:
        ps_script = (
            "$ErrorActionPreference='Stop';$app=$null;$wb=$null;"
            "try {"
            f"$app = New-Object -ComObject {prog_id};"
            "$app.Visible = $false; $app.DisplayAlerts = $false;"
            f"$app.UserName = '{NEUTRAL_AUTHOR}';"
            "Write-Output $app.Version;"
            "$wb = $app.Workbooks.Add();"
            "$ws1 = $wb.Worksheets.Item(1); $ws1.Name = 'TongHop';"
            "$ws1.Cells.Item(1,1).Value2='Chỉ tiêu';"
            "$ws1.Cells.Item(1,2).Value2='Giá trị';"
            "$ws1.Cells.Item(1,3).Value2='Ghi chú';"
            "$ws1.Cells.Item(2,1).Value2='Số lượng A'; $ws1.Cells.Item(2,2).Value2=10;"
            f"$ws1.Cells.Item(2,3).Value2='Mẫu {sample_index:02d}';"
            "$ws1.Cells.Item(3,1).Value2='Số lượng B'; $ws1.Cells.Item(3,2).Value2=20;"
            "$ws1.Cells.Item(4,1).Value2='Số lượng C'; $ws1.Cells.Item(4,2).Value2=30;"
            "$ws1.Cells.Item(5,1).Value2='Tổng'; $ws1.Cells.Item(5,2).Formula='=SUM(B2:B4)';"
            "$ws1.Cells.Item(6,1).Value2='TB'; $ws1.Cells.Item(6,2).Formula='=AVERAGE(B2:B4)';"
            "$ws2 = $wb.Worksheets.Add([System.Reflection.Missing]::Value, $ws1);"
            "$ws2.Name = 'ChiTiet';"
            "$ws2.Cells.Item(1,1).Value2='Mã'; $ws2.Cells.Item(1,2).Value2='Tên';"
            "$ws2.Cells.Item(1,3).Value2='Giá trị';"
            "$ws2.Cells.Item(2,1).Value2='M01'; $ws2.Cells.Item(2,3).Value2=100;"
            "$ws2.Cells.Item(3,1).Value2='M02'; $ws2.Cells.Item(3,3).Value2=250;"
            "$ws2.Cells.Item(4,1).Value2='M03'; $ws2.Cells.Item(4,3).Value2=150;"
            "$ws2.Cells.Item(5,1).Value2='M04'; $ws2.Cells.Item(5,3).Value2=300;"
            "$ws1.Cells.Item(7,1).Value2='ChiTiet'; $ws1.Cells.Item(7,2).Formula='=ChiTiet!C5';"
            "$wb.RemoveDocumentInformation(8);"
            f"$wb.SaveAs('{out_abs}', 51);"
            "} finally {"
            "if ($wb) { $wb.Close($false) }; if ($app) { $app.Quit() }"
            "}"
        )
    argv = ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_script]
    try:
        proc = subprocess.run(argv, capture_output=True, text=True, timeout=120, check=False)
    except subprocess.TimeoutExpired as exc:
        return {
            "status": "failed",
            "version": "unknown",
            "argv": argv,
            "stdout": str(exc.stdout or ""),
            "stderr": str(exc.stderr or ""),
            "reason": "COM automation timed out after 120s.",
        }
    if proc.returncode != 0 or not out_file.is_file():
        stderr_low = (proc.stderr or "").lower()
        if "retrieving the com class factory" in stderr_low or "cannot load com" in stderr_low:
            return {
                "status": "skipped",
                "version": "unavailable",
                "argv": argv,
                "stdout": proc.stdout,
                "stderr": proc.stderr,
                "reason": f"{prog_id} COM class is not installed on this Windows host.",
            }
        return {
            "status": "failed",
            "version": "unknown",
            "argv": argv,
            "stdout": proc.stdout,
            "stderr": proc.stderr,
            "reason": f"COM automation failed with exit code {proc.returncode}.",
        }
    version = (proc.stdout or "").strip().splitlines()[0] if proc.stdout.strip() else "unknown"
    return {
        "status": "generated",
        "version": version,
        "argv": argv,
        "stdout": proc.stdout,
        "stderr": proc.stderr,
    }


def _run_python_docx(sample_index: int, out_file: Path) -> Dict[str, Any]:
    argv = [sys.executable, "-m", "scripts.generate_ooxml_corpus", "--tool", "python_docx"]
    try:
        import docx  # type: ignore[import-not-found]
    except ImportError:
        return {
            "status": "skipped",
            "version": "unavailable",
            "argv": argv,
            "reason": "python-docx is not installed in the current Python environment.",
        }
    doc = docx.Document()
    doc.core_properties.author = NEUTRAL_AUTHOR
    doc.core_properties.last_modified_by = NEUTRAL_AUTHOR
    doc.add_heading(f"Báo cáo thử nghiệm dấu vân tay tài liệu OOXML #{sample_index:02d}", level=1)
    doc.add_paragraph(
        "Nội dung chuẩn tiếng Việt NFC: ă, â, đ, ê, ô, ơ, ư "
        "và dấu thanh huyền, sắc, hỏi, ngã, nặng."
    )
    table = doc.add_table(rows=3, cols=3)
    rows = [
        ("Thành phần", "Định dạng", "Ghi chú"),
        ("Văn bản", "Tiếng Việt NFC", f"Mẫu {sample_index:02d}"),
        ("Bảng dữ liệu", "3 hàng x 3 cột", "Đối chiếu cấu trúc XML"),
    ]
    for r_idx, row_vals in enumerate(rows):
        for c_idx, val in enumerate(row_vals):
            table.cell(r_idx, c_idx).text = val
    if CORPUS_JPG.is_file():
        doc.add_picture(str(CORPUS_JPG))
    out_file.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(out_file))
    return {
        "status": "generated",
        "version": getattr(docx, "__version__", "unknown"),
        "argv": argv,
        "stdout": "",
        "stderr": "",
    }


def _run_openpyxl(sample_index: int, out_file: Path) -> Dict[str, Any]:
    argv = [sys.executable, "-m", "scripts.generate_ooxml_corpus", "--tool", "openpyxl"]
    try:
        import openpyxl  # type: ignore[import-not-found]
    except ImportError:
        return {
            "status": "skipped",
            "version": "unavailable",
            "argv": argv,
            "reason": "openpyxl is not installed in the current Python environment.",
        }
    wb = openpyxl.Workbook()
    wb.properties.creator = NEUTRAL_AUTHOR
    wb.properties.lastModifiedBy = NEUTRAL_AUTHOR
    ws1 = wb.active
    ws1.title = "TongHop"
    ws1.append(["Chỉ tiêu", "Giá trị", "Ghi chú"])
    ws1.append(["Số lượng A", 10, f"Dòng dữ liệu 1 (mẫu {sample_index:02d})"])
    ws1.append(["Số lượng B", 20, "Dòng dữ liệu 2"])
    ws1.append(["Số lượng C", 30, "Dòng dữ liệu 3"])
    ws1.append(["Tổng số lượng", "=SUM(B2:B4)", "Công thức SUM"])
    ws1.append(["Trung bình", "=AVERAGE(B2:B4)", "Công thức AVERAGE"])
    ws1.append(["Tham chiếu ChiTiet", "=ChiTiet!C5", "Tham chiếu chéo sheet"])

    ws2 = wb.create_sheet(title="ChiTiet")
    ws2.append(["Mã mục", "Tên mục", "Giá trị"])
    ws2.append(["M01", "Mẫu thử nghiệm số 1", 100])
    ws2.append(["M02", "Mẫu thử nghiệm số 2", 250])
    ws2.append(["M03", "Mẫu thử nghiệm số 3", 150])
    ws2.append(["M04", "Mẫu thử nghiệm số 4", 300])

    out_file.parent.mkdir(parents=True, exist_ok=True)
    wb.save(str(out_file))
    return {
        "status": "generated",
        "version": getattr(openpyxl, "__version__", "unknown"),
        "argv": argv,
        "stdout": "",
        "stderr": "",
    }


AdapterFn = Callable[[str, int, Path, Optional[str]], Dict[str, Any]]


def _default_dispatch(
    tool_id: str, sample_index: int, out_file: Path, soffice_override: Optional[str]
) -> Dict[str, Any]:
    if tool_id in ("libreoffice_writer", "libreoffice_calc"):
        return _run_libreoffice(tool_id, sample_index, out_file, soffice_override)
    if tool_id in ("ms_word", "ms_excel"):
        return _run_ms_office_com(tool_id, sample_index, out_file)
    if tool_id == "python_docx":
        return _run_python_docx(sample_index, out_file)
    if tool_id == "openpyxl":
        return _run_openpyxl(sample_index, out_file)
    raise ValueError(f"Unsupported tool: {tool_id}")


def generate_ooxml_corpus(
    *,
    data_dir: Path,
    tools: Sequence[str] = ALL_TOOLS,
    count: int = 5,
    start_index: int = 1,
    soffice_override: Optional[str] = None,
    forbidden_terms: Sequence[str] = (),
    dispatcher: AdapterFn = _default_dispatch,
) -> Dict[str, Any]:
    """Run automated OOXML corpus generation and update ooxml_metadata.json atomically.

    Samples are numbered ``start_index`` .. ``start_index + count - 1`` so that a later run
    (e.g. the #50 held-out set) carries different content markers from earlier runs.
    """
    if start_index < 1:
        raise ValueError("start_index must be >= 1")
    run_id = f"run-{secrets.token_hex(4)}"
    run_dir = data_dir / "ooxml_corpus" / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    os_info = _os_info()

    run_samples: List[Dict[str, Any]] = []
    for tool_id in tools:
        software_name, doc_type = TOOL_META[tool_id]
        for idx in range(start_index, start_index + count):
            sample_id = f"{run_id}-{tool_id}-{idx:02d}"
            out_file = run_dir / f"{tool_id}_{idx:02d}.{doc_type}"
            result = dispatcher(tool_id, idx, out_file, soffice_override)
            status = result["status"]
            record: Dict[str, Any] = {
                "id": sample_id,
                "run_id": run_id,
                "software": {
                    "name": software_name,
                    "version": str(result.get("version", "unknown")),
                },
                "os": os_info,
                "document_type": doc_type,
                "creation_mode": "automated",
                "argv": list(result.get("argv") or [tool_id]),
                "label": software_name,
                "label_basis": f"Automated invocation via {tool_id} adapter",
                "status": status,
            }
            if status == "generated" and out_file.is_file():
                violations = check_ooxml_docprops(out_file, forbidden_terms=forbidden_terms)
                if violations:
                    record["status"] = "failed"
                    record["docprops_clean"] = False
                    record["reason"] = "docProps sanitization failed: " + "; ".join(violations)
                else:
                    raw = out_file.read_bytes()
                    rel_posix = out_file.relative_to(data_dir).as_posix()
                    record["path"] = rel_posix
                    record["size"] = len(raw)
                    record["sha256"] = hashlib.sha256(raw).hexdigest()
                    record["docprops_clean"] = True
            else:
                record["reason"] = str(
                    result.get("reason") or f"{tool_id} did not generate sample."
                )
            run_samples.append(record)

    run_report = {
        "run_id": run_id,
        "created_at": _utc_now_iso(),
        "os": os_info,
        "tools": list(tools),
        "count_per_tool": count,
        "start_index": start_index,
        "samples": run_samples,
    }
    _atomic_json(run_dir / "metadata.json", run_report)

    meta_path = data_dir / "ooxml_metadata.json"
    catalogue = _load_or_init_catalogue(meta_path)
    catalogue.setdefault("runs", []).append(
        {
            "run_id": run_id,
            "created_at": run_report["created_at"],
            "os": os_info,
            "metadata": (run_dir / "metadata.json").relative_to(data_dir).as_posix(),
        }
    )
    catalogue.setdefault("samples", []).extend(run_samples)
    errors = validate_catalogue(catalogue)
    if errors:
        raise ValueError(
            "Generated catalogue failed ooxml-corpus/v1 validation: " + "; ".join(errors)
        )
    _atomic_json(meta_path, catalogue)
    return run_report


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=ROOT / "data")
    parser.add_argument("--tool", action="append", choices=ALL_TOOLS, default=None)
    parser.add_argument("--count", type=int, default=5)
    parser.add_argument("--start-index", type=int, default=1)
    parser.add_argument("--soffice", type=str, default=None)
    parser.add_argument("--forbid", action="append", default=[])
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    if args.start_index < 1:
        parser.error("--start-index must be >= 1")
    tools = tuple(args.tool) if args.tool else ALL_TOOLS
    report = generate_ooxml_corpus(
        data_dir=args.data_dir,
        tools=tools,
        count=args.count,
        start_index=args.start_index,
        soffice_override=args.soffice,
        forbidden_terms=args.forbid,
    )
    counts = {"generated": 0, "skipped": 0, "failed": 0}
    for sample in report["samples"]:
        counts[sample["status"]] = counts.get(sample["status"], 0) + 1
    print(f"Run: {report['run_id']} Summary: {json.dumps(counts)}")
    if counts["failed"] > 0:
        return 1
    return 0 if counts["generated"] > 0 else 2


if __name__ == "__main__":
    raise SystemExit(main())
