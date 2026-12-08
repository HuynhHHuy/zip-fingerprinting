"""Build the modified-document variants of the #72 test set from native Word samples.

Implements section 3 of docs/research/ooxml-072-preregistration.md. For each source ``.docx``:

- ``va``: edit ``word/document.xml`` and re-zip with :mod:`zipfile` (scenario a of #51);
- ``vc``: set ``<Application>`` to ``LibreOffice/24.8.3`` and re-zip (scenario c of #51);
- ``vp``: open with python-docx, add a paragraph, save;
- ``ve``: as ``va`` but replace ``docProps/app.xml`` with python-docx's default template
  (known evasion, reported only).

This script never runs the classifier or the tampering detector.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence
import zipfile

KINDS = ("va", "vc", "vp", "ve")
EDIT_MARKER = "Đoạn này được thêm sau khi tạo tài liệu (#72)."
SPOOFED_APPLICATION = "LibreOffice/24.8.3"
_DOCUMENT = "word/document.xml"
_APP_XML = "docProps/app.xml"
_APPLICATION_RE = re.compile(rb"(<Application>)([^<]*)(</Application>)")
_TEXT_RE = re.compile(rb"(<w:t(?:\s[^>]*)?>)([^<]*)(</w:t>)")

_RECIPES = {
    "va": "edit word/document.xml (append marker to first w:t), re-zip with zipfile ZIP_DEFLATED",
    "vc": f"set <Application> to {SPOOFED_APPLICATION}, re-zip with zipfile ZIP_DEFLATED",
    "vp": "python-docx Document(src).add_paragraph(marker).save(dst)",
    "ve": "as va, and replace docProps/app.xml with the python-docx default template bytes",
}

PythonDocxEdit = Callable[[Path, Path], None]


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _read_members(src: Path) -> List[tuple[str, bytes]]:
    with zipfile.ZipFile(src) as zf:
        return [(info.filename, zf.read(info.filename)) for info in zf.infolist()]


def _write_members(dst: Path, members: Sequence[tuple[str, bytes]]) -> None:
    # writestr(name, ...) uses the current local time and the platform's defaults, like a script
    # that edits an OOXML package with the standard library.
    with zipfile.ZipFile(dst, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for name, data in members:
            zf.writestr(name, data)


def _edit_document(data: bytes) -> bytes:
    marker = (" " + EDIT_MARKER).encode("utf-8")
    edited, count = _TEXT_RE.subn(lambda m: m.group(1) + m.group(2) + marker + m.group(3), data, 1)
    if count != 1:
        raise ValueError("word/document.xml has no <w:t> element to edit.")
    return edited


def spoof_application(app_xml: bytes, application: str) -> bytes:
    """Return ``app_xml`` with the ``<Application>`` value replaced."""
    replaced, count = _APPLICATION_RE.subn(
        lambda m: m.group(1) + application.encode("utf-8") + m.group(3), app_xml, 1
    )
    if count != 1:
        raise ValueError("docProps/app.xml has no <Application> element.")
    return replaced


def rezip_with_document_edit(src: Path, dst: Path, *, app_xml: Optional[bytes] = None) -> None:
    """Edit ``word/document.xml`` and re-zip; optionally replace ``docProps/app.xml``."""
    members = _read_members(src)
    names = [n for n, _ in members]
    if _DOCUMENT not in names:
        raise ValueError(f"{src.name} has no {_DOCUMENT}.")
    out: List[tuple[str, bytes]] = []
    for name, data in members:
        if name == _DOCUMENT:
            data = _edit_document(data)
        elif name == _APP_XML and app_xml is not None:
            data = app_xml
        out.append((name, data))
    _write_members(dst, out)


def rezip_with_spoofed_application(src: Path, dst: Path) -> None:
    """Set ``<Application>`` in ``docProps/app.xml`` to a LibreOffice string and re-zip."""
    members = _read_members(src)
    if _APP_XML not in [n for n, _ in members]:
        raise ValueError(f"{src.name} has no {_APP_XML}.")
    _write_members(
        dst,
        [
            (n, spoof_application(d, SPOOFED_APPLICATION) if n == _APP_XML else d)
            for n, d in members
        ],
    )


def python_docx_edit(src: Path, dst: Path) -> None:
    """Open ``src`` with python-docx, add one paragraph and save to ``dst``."""
    import docx  # type: ignore[import-not-found,import-untyped,unused-ignore]

    document = docx.Document(str(src))
    document.add_paragraph(EDIT_MARKER)
    document.save(str(dst))


def build_variants(
    sources: Sequence[Path],
    output_dir: Path,
    *,
    template_app_xml: Path,
    python_docx_edit: PythonDocxEdit = python_docx_edit,
) -> Dict[str, Any]:
    """Create ``va``/``vc``/``vp``/``ve`` for every source and write ``variants.json``."""
    if output_dir.exists() and any(output_dir.iterdir()):
        raise ValueError(f"Output directory is not empty: {output_dir}")
    template = template_app_xml.read_bytes()
    for kind in KINDS:
        (output_dir / kind).mkdir(parents=True, exist_ok=True)

    rows: List[Dict[str, Any]] = []
    for src in sorted(sources, key=lambda p: p.name):
        source_sha = _sha256(src.read_bytes())
        for kind in KINDS:
            rel = f"{kind}/{kind}_{src.name}"
            dst = output_dir / rel
            if kind == "va":
                rezip_with_document_edit(src, dst)
            elif kind == "vc":
                rezip_with_spoofed_application(src, dst)
            elif kind == "vp":
                python_docx_edit(src, dst)
            else:
                rezip_with_document_edit(src, dst, app_xml=template)
            rows.append(
                {
                    "kind": kind,
                    "source": src.name,
                    "source_sha256": source_sha,
                    "path": rel,
                    "sha256": _sha256(dst.read_bytes()),
                    "recipe": _RECIPES[kind],
                }
            )
    rows.sort(key=lambda r: (r["source"], KINDS.index(r["kind"])))
    manifest: Dict[str, Any] = {
        "preregistration": "docs/research/ooxml-072-preregistration.md",
        "template_app_xml_sha256": _sha256(template),
        "edit_marker": EDIT_MARKER,
        "variants": rows,
    }
    (output_dir / "variants.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return manifest


def _default_template() -> Path:
    import docx  # type: ignore[import-not-found,import-untyped,unused-ignore]

    return (
        Path(docx.__file__).parent / "templates" / "default-docx-template" / "docProps" / "app.xml"
    )


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--source", action="append", required=True, help="native Word .docx")
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--template-app-xml", help="defaults to the installed python-docx template")
    args = parser.parse_args(argv)
    try:
        template = Path(args.template_app_xml) if args.template_app_xml else _default_template()
        manifest = build_variants(
            [Path(s) for s in args.source], Path(args.output_dir), template_app_xml=template
        )
    except (OSError, ValueError, zipfile.BadZipFile) as exc:
        sys.stderr.write(f"Error: {exc}\n")
        return 2
    print(f"{len(manifest['variants'])} variants written to {args.output_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
