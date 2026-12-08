"""Evaluate ``tampering_suspected`` per sample group (#72).

Implements section 4 of docs/research/ooxml-072-preregistration.md. Each group is given as
``NAME=EXPECT:PATH``:

- ``EXPECT`` is ``clean`` (met when no sample is flagged), ``tampered`` (met when every sample
  is flagged) or ``report`` (reported only);
- ``PATH`` is either an ``ooxml-corpus/v1`` data dir (its ``generated`` samples, SHA-256
  verified) or a plain directory (every ``.docx``/``.xlsx`` in it).

Every file goes through the CLI ``zip-fingerprint ooxml``.
"""

from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
from pathlib import Path
import platform
import sys
from typing import Any, Dict, List, Optional, Sequence, Tuple

from experiments.evaluate_ooxml import (
    Predictor,
    _atomic_json,
    _git,
    _git_dirty,
    _load_catalogue,
    _resolve,
    cli_predictor,
)

PREREGISTRATION = "docs/research/ooxml-072-preregistration.md"
EXPECTATIONS = ("clean", "tampered", "report")
_SUFFIXES = (".docx", ".xlsx")


@dataclass(frozen=True)
class Group:
    """One preregistered sample group."""

    name: str
    expect: str
    path: Path


def parse_group(spec: str) -> Group:
    """Parse ``NAME=EXPECT:PATH``."""
    name, sep, rest = spec.partition("=")
    expect, sep2, path = rest.partition(":")
    if not sep or not sep2 or not name or not path or expect not in EXPECTATIONS:
        raise ValueError(
            f"Invalid group {spec!r}; expected NAME=EXPECT:PATH with EXPECT in {EXPECTATIONS}."
        )
    return Group(name, expect, Path(path))


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _group_files(group: Group) -> Tuple[List[Path], int]:
    if (group.path / "ooxml_metadata.json").is_file():
        catalogue = _load_catalogue(group.path)
        files: List[Path] = []
        excluded = 0
        for sample in catalogue["samples"]:
            if sample.get("status") != "generated":
                excluded += 1
                continue
            target = _resolve(group.path, str(sample["path"]))
            if _sha256(target) != sample.get("sha256"):
                raise ValueError(f"SHA-256 mismatch for {sample['path']} in group {group.name}.")
            files.append(target)
        return files, excluded
    if not group.path.is_dir():
        raise ValueError(f"Group {group.name}: {group.path} is not a directory.")
    files = sorted(p for p in group.path.iterdir() if p.is_file() and p.suffix in _SUFFIXES)
    return files, 0


def evaluate(
    groups: Sequence[Group],
    predictor: Optional[Predictor] = None,
    predictor_name: str = "cli",
) -> Dict[str, Any]:
    """Run every file of every group through the predictor and build the report."""
    predict = predictor or cli_predictor
    samples: List[Dict[str, Any]] = []
    summary_groups: Dict[str, Dict[str, Any]] = {}
    for group in groups:
        files, excluded = _group_files(group)
        if not files:
            raise ValueError(f"Group {group.name} has no samples.")
        warning_codes: Counter[str] = Counter()
        note_codes: Counter[str] = Counter()
        suspected = 0
        for path in files:
            result = predict(path)
            tampering = result.get("tampering") or {}
            flagged = bool(tampering.get("tampering_suspected", False))
            warns = [str(w["code"]) for w in tampering.get("warnings", [])]
            notes = [str(n["code"]) for n in tampering.get("notes", [])]
            suspected += flagged
            warning_codes.update(warns)
            note_codes.update(notes)
            samples.append(
                {
                    "group": group.name,
                    "file": path.name,
                    "sha256": _sha256(path),
                    "status": result.get("status"),
                    "predicted": result.get("predicted_software"),
                    "tampering_suspected": flagged,
                    "warnings": warns,
                    "notes": notes,
                    "predictor": predictor_name,
                }
            )
        meets: Optional[bool]
        if group.expect == "clean":
            meets = suspected == 0
        elif group.expect == "tampered":
            meets = suspected == len(files)
        else:
            meets = None
        summary_groups[group.name] = {
            "expect": group.expect,
            "total": len(files),
            "suspected": suspected,
            "meets": meets,
            "excluded": excluded,
            "warning_codes": dict(sorted(warning_codes.items())),
            "note_codes": dict(sorted(note_codes.items())),
        }
    criteria = [g["meets"] for g in summary_groups.values() if g["meets"] is not None]
    return {
        "preregistration": PREREGISTRATION,
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "environment": {
            "git_commit": _git("rev-parse", "HEAD"),
            "git_dirty": _git_dirty(),
            "python": platform.python_version(),
        },
        "summary": {"criteria_met": bool(criteria) and all(criteria), "evaluated": len(samples)},
        "groups": summary_groups,
        "samples": samples,
    }


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--group", action="append", required=True, help="NAME=EXPECT:PATH")
    parser.add_argument("--output", required=True)
    args = parser.parse_args(argv)
    try:
        groups = [parse_group(g) for g in args.group]
        report = evaluate(groups)
    except (OSError, ValueError, RuntimeError) as exc:
        sys.stderr.write(f"Error: {exc}\n")
        return 2
    _atomic_json(Path(args.output), report)
    for name, g in report["groups"].items():
        print(
            f"{name}: {g['suspected']}/{g['total']} suspected "
            f"(expect {g['expect']}, meets {g['meets']})"
        )
    print(f"criteria_met={report['summary']['criteria_met']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
