"""Evaluate the OOXML classifier on ooxml-corpus/v1 catalogues (#50).

Implements section 6 of docs/research/ooxml-050-preregistration.md:
- ground truth from ``software.name`` (section 4);
- each sample is classified through the CLI ``zip-fingerprint ooxml``;
- accuracy counts ``ambiguous``/``unknown``/``not_opc`` as wrong; threshold 95 %;
- confusion matrix, per-label accuracy, candidate coverage, unique-SHA-256 figures and the
  secondary ``tampering_suspected`` rate.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from typing import Any, Callable, Dict, List, Optional, Sequence

ROOT = Path(__file__).resolve().parents[1]
PREREGISTRATION = "docs/research/ooxml-050-preregistration.md"
THRESHOLD = 0.95
LABELS = (
    "Microsoft Office",
    "python-docx/openpyxl",
    "WPS Office",
    "LibreOffice",
    "Google Docs/Sheets",
)
NON_CLASSIFIED = ("ambiguous", "unknown", "not_opc")
_LABEL_BY_SOFTWARE = {
    "Microsoft Word": "Microsoft Office",
    "Microsoft Excel": "Microsoft Office",
    "python-docx": "python-docx/openpyxl",
    "openpyxl": "python-docx/openpyxl",
    "LibreOffice Writer": "LibreOffice",
    "LibreOffice Calc": "LibreOffice",
    "WPS Office Writer": "WPS Office",
    "WPS Office Spreadsheets": "WPS Office",
    "Google Docs": "Google Docs/Sheets",
    "Google Sheets": "Google Docs/Sheets",
}

Predictor = Callable[[Path], Dict[str, Any]]


def label_for(software_name: str) -> str:
    """Map a catalogue ``software.name`` to its preregistered label (section 4)."""
    try:
        return _LABEL_BY_SOFTWARE[software_name]
    except KeyError:
        raise ValueError(f"No preregistered label for software {software_name!r}.") from None


def cli_predictor(path: Path) -> Dict[str, Any]:
    """Classify one file through ``python -m zip_fingerprint ooxml`` and return its JSON."""
    env = dict(os.environ)
    src = str(ROOT / "src")
    env["PYTHONPATH"] = src + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    proc = subprocess.run(
        [sys.executable, "-m", "zip_fingerprint", "ooxml", str(path), "--format", "json"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=env,
        timeout=120,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"zip-fingerprint ooxml failed on {path.name}: {proc.stderr.strip()}")
    result: Dict[str, Any] = json.loads(proc.stdout)
    return result


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _load_catalogue(data_dir: Path) -> Dict[str, Any]:
    meta = data_dir / "ooxml_metadata.json"
    if not meta.is_file():
        raise ValueError(f"Catalogue not found: {meta}")
    data = json.loads(meta.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("samples"), list):
        raise ValueError(f"{meta} has no 'samples' list.")
    return data


def _resolve(data_dir: Path, rel: str) -> Path:
    base = data_dir.resolve()
    target = (base / rel).resolve()
    if base != target and base not in target.parents:
        raise ValueError(f"Sample path escapes data dir: {rel!r}")
    return target


def _top_labels(candidates: Sequence[Dict[str, Any]]) -> List[str]:
    if not candidates:
        return []
    best = max(float(c["score"]) for c in candidates)
    return [str(c["software"]) for c in candidates if float(c["score"]) == best]


def _ratio(correct: int, total: int) -> float:
    return round(correct / total, 4) if total else 0.0


def _metrics(rows: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    correct = sum(1 for r in rows if r["correct"])
    return {
        "evaluated": len(rows),
        "correct": correct,
        "accuracy": _ratio(correct, len(rows)),
    }


def evaluate(
    data_dirs: Sequence[Path],
    predictor: Optional[Predictor] = None,
    predictor_name: str = "cli",
) -> Dict[str, Any]:
    """Evaluate every ``generated`` sample of the given catalogues and build the report."""
    predict = predictor or cli_predictor
    rows: List[Dict[str, Any]] = []
    excluded: List[Dict[str, Any]] = []
    catalogues: List[Dict[str, Any]] = []

    for data_dir in data_dirs:
        catalogue = _load_catalogue(data_dir)
        catalogues.append(
            {
                "data_dir": data_dir.name,
                "sha256": _sha256(data_dir / "ooxml_metadata.json"),
                "samples": len(catalogue["samples"]),
            }
        )
        for sample in catalogue["samples"]:
            name = str(sample.get("software", {}).get("name", ""))
            if sample.get("status") != "generated":
                excluded.append(
                    {"id": sample.get("id"), "software": name, "status": sample.get("status")}
                )
                continue
            truth = label_for(name)
            path = _resolve(data_dir, str(sample["path"]))
            actual = _sha256(path)
            if actual != sample.get("sha256"):
                raise ValueError(f"SHA-256 mismatch for {sample.get('id')}: {actual}")
            result = predict(path)
            status = str(result.get("status"))
            predicted = result.get("predicted_software")
            outcome = predicted if status == "classified" else status
            candidates = list(result.get("candidates") or [])
            tampering = result.get("tampering") or {}
            rows.append(
                {
                    "id": sample.get("id"),
                    "software": name,
                    "label": truth,
                    "sha256": actual,
                    "status": status,
                    "predicted": predicted,
                    "outcome": outcome,
                    "correct": status == "classified" and predicted == truth,
                    "top_candidates": _top_labels(candidates),
                    "tampering_suspected": bool(tampering.get("tampering_suspected", False)),
                    "predictor": predictor_name,
                }
            )

    columns = list(LABELS) + list(NON_CLASSIFIED)
    confusion: Dict[str, Dict[str, int]] = {label: {col: 0 for col in columns} for label in LABELS}
    for row in rows:
        col = row["outcome"] if row["outcome"] in columns else "unknown"
        confusion[row["label"]][col] += 1

    per_label = {
        label: {
            "correct": sum(1 for r in rows if r["label"] == label and r["correct"]),
            "total": sum(1 for r in rows if r["label"] == label),
        }
        for label in LABELS
        if any(r["label"] == label for r in rows)
    }
    covered = sum(1 for r in rows if r["label"] in r["top_candidates"])

    seen: Dict[str, Dict[str, Any]] = {}
    for row in rows:
        seen.setdefault(row["sha256"], row)

    summary = _metrics(rows)
    summary.update(
        threshold=THRESHOLD,
        meets_threshold=bool(rows) and summary["accuracy"] >= THRESHOLD,
        tampering_suspected=sum(1 for r in rows if r["tampering_suspected"]),
    )
    return {
        "preregistration": PREREGISTRATION,
        "created_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "environment": {
            "git_commit": _git("rev-parse", "HEAD"),
            "git_dirty": _git_dirty(),
            "python": sys.version.split()[0],
        },
        "predictor": predictor_name,
        "catalogues": catalogues,
        "summary": summary,
        "per_label": per_label,
        "confusion_matrix": confusion,
        "candidate_coverage": {
            "covered": covered,
            "total": len(rows),
            "ratio": _ratio(covered, len(rows)),
        },
        "unique_sha256": _metrics(list(seen.values())),
        "excluded": excluded,
        "samples": rows,
    }


def _git(*args: str) -> Optional[str]:
    try:
        proc = subprocess.run(
            ["git", *args], cwd=ROOT, capture_output=True, text=True, timeout=10, check=True
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return proc.stdout.strip()


def _git_dirty() -> Optional[bool]:
    status = _git("status", "--porcelain")
    return bool(status) if status is not None else None


def _atomic_json(path: Path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(payload, handle, indent=2, ensure_ascii=False)
            handle.write("\n")
        os.replace(tmp, path)
    except Exception:
        Path(tmp).unlink(missing_ok=True)
        raise


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument(
        "--data-dir",
        type=Path,
        action="append",
        required=True,
        help="Directory containing ooxml_metadata.json (repeatable)",
    )
    parser.add_argument("--output", type=Path, help="Write the JSON report here")
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        report = evaluate(args.data_dir)
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    if args.output:
        _atomic_json(args.output, report)
    s = report["summary"]
    cov = report["candidate_coverage"]
    print(
        f"accuracy {s['correct']}/{s['evaluated']} = {s['accuracy']:.4f} "
        f"(threshold {s['threshold']}, meets={s['meets_threshold']}); "
        f"coverage {cov['covered']}/{cov['total']}; tampering_suspected {s['tampering_suspected']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
