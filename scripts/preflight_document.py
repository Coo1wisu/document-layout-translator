#!/usr/bin/env python3
"""Identify a document's real format and suggest a layout-preserving route."""

from __future__ import annotations

import argparse
import json
import sys
import zipfile
from pathlib import Path


def fail(message: str) -> int:
    print(f"ERROR: {message}", file=sys.stderr)
    return 2


def detect_zip_format(path: Path) -> str | None:
    try:
        with zipfile.ZipFile(path) as archive:
            names = set(archive.namelist())
    except (zipfile.BadZipFile, OSError):
        return None
    if "word/document.xml" in names:
        return "docx"
    if "xl/workbook.xml" in names:
        return "xlsx"
    if "ppt/presentation.xml" in names:
        return "pptx"
    return None


def pdf_info(path: Path) -> dict[str, object]:
    result: dict[str, object] = {
        "pages": None,
        "encrypted": None,
        "has_text_layer": None,
        "has_images": None,
    }
    try:
        from pypdf import PdfReader
    except ImportError:
        result["note"] = "Install pypdf to inspect pages and text layers."
        return result

    try:
        reader = PdfReader(str(path))
        result["encrypted"] = bool(reader.is_encrypted)
        if reader.is_encrypted:
            return result
        result["pages"] = len(reader.pages)
        text_length = 0
        image_count = 0
        for page in reader.pages:
            try:
                text_length += len((page.extract_text() or "").strip())
            except Exception:
                pass
            try:
                image_count += len(page.images)
            except Exception:
                pass
        result["has_text_layer"] = text_length >= 20
        result["has_images"] = image_count > 0
    except Exception as exc:
        result["note"] = f"Could not inspect PDF: {exc}"
    return result


def inspect(path: Path) -> dict[str, object]:
    with path.open("rb") as stream:
        raw = stream.read(8192)
    suffix = path.suffix.lower()
    detected = "unknown"
    route = "inspect-manually"
    details: dict[str, object] = {}

    if raw.lstrip().startswith(b"%PDF-"):
        detected = "pdf"
        details = pdf_info(path)
        if details.get("encrypted"):
            route = "decrypt-before-translation"
        elif details.get("has_text_layer"):
            route = "pdf-text-overlay"
        elif details.get("has_images"):
            route = "pdf-scan-ocr"
        else:
            route = "inspect-pdf-content"
    elif raw.startswith(b"PK\x03\x04"):
        detected = detect_zip_format(path) or "zip-or-ooxml"
        route = {
            "docx": "edit-docx-natively",
            "xlsx": "edit-xlsx-natively",
            "pptx": "edit-pptx-natively",
        }.get(detected, "inspect-archive")
    elif raw.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"):
        detected = "legacy-office-ole"
        route = "convert-to-modern-office"
    elif raw.startswith(b"\x89PNG\r\n\x1a\n"):
        detected = "image-png"
        route = "ocr-and-layout-analysis"
    elif raw.startswith(b"\xff\xd8\xff"):
        detected = "image-jpeg"
        route = "ocr-and-layout-analysis"
    elif raw[:4] in (b"II*\x00", b"MM\x00*"):
        detected = "image-tiff"
        route = "ocr-and-layout-analysis"
    elif raw.startswith(b"BM"):
        detected = "image-bmp"
        route = "ocr-and-layout-analysis"
    else:
        try:
            text_prefix = raw.decode("utf-8", errors="ignore").lstrip().lower()
        except Exception:
            text_prefix = ""
        if text_prefix.startswith(("<!doctype html", "<html")):
            detected = "html"
            route = "edit-dom-and-print"
        elif suffix in {".md", ".markdown"}:
            detected = "markdown"
            route = "edit-markdown-and-render"
        elif suffix in {".txt", ".text"}:
            detected = "text"
            route = "text-only-translation"

    return {
        "path": str(path.resolve()),
        "extension": suffix,
        "detected_format": detected,
        "recommended_route": route,
        "details": details,
        "source_should_remain_unchanged": True,
    }


def main() -> int:
    if sys.version_info < (3, 10):
        return fail("Python 3.10 or newer is required.")

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--json", action="store_true", dest="as_json")
    args = parser.parse_args()

    source = args.source.expanduser().resolve()
    if not source.is_file():
        return fail(f"Source file not found: {source}")

    result = inspect(source)
    if args.as_json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(f"Format: {result['detected_format']}")
        print(f"Route: {result['recommended_route']}")
        for key, value in dict(result["details"]).items():
            print(f"{key}: {value}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
