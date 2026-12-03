#!/usr/bin/env python3
"""Check dependencies for document-layout-translator."""

from __future__ import annotations

import argparse
import importlib.metadata
import importlib.util
import json
import os
import shutil
import sys
import urllib.request
from pathlib import Path
from typing import Any


MODULES = {
    "Pillow": "PIL",
    "pypdf": "pypdf",
    "pdfplumber": "pdfplumber",
    "reportlab": "reportlab",
    "python-docx": "docx",
    "fonttools": "fontTools",
}
PROFILES = {
    "core": [],
    "pdf": ["Pillow", "pypdf", "pdfplumber", "reportlab"],
    "raster": ["Pillow", "reportlab"],
    "scan": ["Pillow", "reportlab"],
    "docx": ["python-docx", "fonttools"],
    "full": ["Pillow", "pypdf", "pdfplumber", "reportlab", "python-docx", "fonttools"],
}


def module_check(distribution: str) -> dict[str, Any]:
    import_name = MODULES[distribution]
    available = importlib.util.find_spec(import_name) is not None
    version = None
    if available:
        try:
            version = importlib.metadata.version(distribution)
        except importlib.metadata.PackageNotFoundError:
            pass
    return {
        "name": distribution,
        "kind": "python-package",
        "available": available,
        "version": version,
    }


def import_check(name: str, import_name: str) -> dict[str, Any]:
    available = importlib.util.find_spec(import_name) is not None
    version = None
    if available:
        try:
            version = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            pass
    return {
        "name": name,
        "kind": "python-package",
        "available": available,
        "version": version,
    }


def command_check(name: str) -> dict[str, Any]:
    path = shutil.which(name)
    return {
        "name": name,
        "kind": "system-command",
        "available": bool(path),
        "path": path,
    }


def xiaomi_ocr_check(url: str | None) -> dict[str, Any]:
    configured = url or os.environ.get("XIAOMI_OCR_LOCAL_URL")
    result = {
        "name": "Xiaomi-OCR-0 local endpoint",
        "kind": "ocr-backend",
        "available": False,
        "url": configured,
    }
    if not configured:
        return result
    endpoint = configured.rstrip("/") + "/models"
    try:
        request = urllib.request.Request(endpoint, headers={"User-Agent": "document-layout-translator"})
        with urllib.request.urlopen(request, timeout=3) as response:
            result["available"] = 200 <= response.status < 300
            result["endpoint"] = endpoint
    except Exception as exc:
        result["error"] = str(exc)
    return result


def ocr_check(backend: str, url: str | None) -> dict[str, Any]:
    if backend == "auto":
        candidates = [
            command_check("tesseract"),
            import_check("paddleocr", "paddleocr"),
            import_check("rapidocr-onnxruntime", "rapidocr_onnxruntime"),
            import_check("rapidocr", "rapidocr"),
            import_check("easyocr", "easyocr"),
            xiaomi_ocr_check(url),
        ]
        selected = next((item for item in candidates if item["available"]), None)
        return {
            "name": "OCR backend (auto)",
            "kind": "ocr-backend",
            "available": selected is not None,
            "selected": selected["name"] if selected else None,
            "candidates": candidates,
            "required": True,
        }
    if backend == "tesseract":
        item = command_check("tesseract")
    elif backend == "paddleocr":
        item = import_check("paddleocr", "paddleocr")
    elif backend == "rapidocr":
        item = import_check("rapidocr_onnxruntime", "rapidocr_onnxruntime")
        if not item["available"]:
            item = import_check("rapidocr", "rapidocr")
    elif backend == "easyocr":
        item = import_check("easyocr", "easyocr")
    elif backend == "xiaomi-ocr":
        item = xiaomi_ocr_check(url)
    else:
        item = {"name": backend, "kind": "ocr-backend", "available": False}
    item["required"] = True
    item["backend"] = backend
    return item


def font_check(path_text: str) -> dict[str, Any]:
    path = Path(path_text).expanduser().resolve()
    result = {
        "name": path_text,
        "kind": "font",
        "available": path.is_file(),
        "required": True,
        "path": str(path),
    }
    if result["available"] and importlib.util.find_spec("PIL"):
        try:
            from PIL import ImageFont

            ImageFont.truetype(str(path), 12, index=0)
            result["loadable"] = True
        except Exception as exc:
            result["loadable"] = False
            result["error"] = str(exc)
    return result


def profile_requirements(profile: str, ocr_backend: str | None, ocr_url: str | None) -> list[dict[str, Any]]:
    checks = []
    python_ok = sys.version_info >= (3, 10)
    checks.append(
        {
            "name": "Python",
            "kind": "runtime",
            "available": python_ok,
            "version": sys.version.split()[0],
            "executable": sys.executable,
            "required": True,
        }
    )
    for package in PROFILES[profile]:
        item = module_check(package)
        item["required"] = True
        checks.append(item)
    if profile in {"pdf", "scan", "full"}:
        for command in ("pdftoppm", "pdfinfo"):
            item = command_check(command)
            item["required"] = True
            checks.append(item)
    if ocr_backend:
        checks.append(ocr_check(ocr_backend, ocr_url))
    return checks


def install_hint(
    profile: str,
    missing: list[dict[str, Any]],
    ocr_backend: str | None,
) -> list[str]:
    hints = []
    packages = [item["name"] for item in missing if item["kind"] == "python-package"]
    commands = [item["name"] for item in missing if item["kind"] == "system-command"]
    ocr_missing = any(item["kind"] == "ocr-backend" for item in missing)
    if packages:
        hints.append(
            f"{sys.executable} -m pip install -r "
            f"{Path(__file__).resolve().parent.parent / 'requirements.txt'}"
        )
    if "pdftoppm" in commands or "pdfinfo" in commands:
        if sys.platform == "darwin":
            hints.append("brew install poppler")
        elif sys.platform.startswith("win"):
            hints.append("Install Poppler and add its bin directory to PATH.")
        else:
            hints.append("Install Poppler with your package manager, for example: sudo apt-get install poppler-utils")
    if ocr_missing and ocr_backend == "tesseract":
        if sys.platform == "darwin":
            hints.append("brew install tesseract")
        elif sys.platform.startswith("win"):
            hints.append("Install Tesseract OCR and add tesseract.exe to PATH.")
        else:
            hints.append("Install Tesseract OCR with your package manager.")
    elif ocr_missing and ocr_backend == "paddleocr":
        hints.append("Install PaddleOCR and a compatible PaddlePaddle runtime.")
    elif ocr_missing and ocr_backend == "rapidocr":
        hints.append("Install rapidocr-onnxruntime or the current RapidOCR package.")
    elif ocr_missing and ocr_backend == "easyocr":
        hints.append("Install EasyOCR and its selected model dependencies.")
    elif ocr_missing and ocr_backend == "xiaomi-ocr":
        hints.append(
            "Set up a local Xiaomi-OCR-0 endpoint and set XIAOMI_OCR_LOCAL_URL, "
            "or pass --ocr-url."
        )
    elif ocr_missing and ocr_backend == "auto":
        hints.append(
            "Install Tesseract, PaddleOCR, RapidOCR, or EasyOCR, or configure "
            "a local Xiaomi-OCR-0 endpoint."
        )
    if any(item["kind"] == "font" for item in missing):
        hints.append("Replace each missing --font path with an installed font that covers the target language.")
    if missing:
        rerun = f"Then rerun: {sys.executable} {Path(__file__).resolve()} --profile {profile}"
        if ocr_backend:
            rerun += f" --ocr-backend {ocr_backend}"
        hints.append(rerun)
    return hints


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=sorted(PROFILES), default="core")
    parser.add_argument("--font", action="append", default=[], help="Font path to verify; repeatable")
    parser.add_argument(
        "--ocr-backend",
        choices=["auto", "tesseract", "paddleocr", "rapidocr", "easyocr", "xiaomi-ocr"],
        help="OCR backend to verify; omitted means no OCR check",
    )
    parser.add_argument("--ocr-url", help="Loopback URL for Xiaomi-OCR-0, usually .../v1")
    parser.add_argument("--json", action="store_true", dest="as_json")
    args = parser.parse_args()

    checks = profile_requirements(args.profile, args.ocr_backend, args.ocr_url)
    checks.extend(font_check(path) for path in args.font)
    missing = [item for item in checks if item.get("required", False) and not item["available"]]
    result = {
        "status": "failed" if missing else "passed",
        "profile": args.profile,
        "python": sys.version.split()[0],
        "checks": checks,
        "install_actions": install_hint(args.profile, missing, args.ocr_backend),
    }
    if args.as_json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(f"Environment: {result['status']}")
        for item in checks:
            version = f" {item['version']}" if item.get("version") else ""
            print(f"[{'OK' if item['available'] else 'MISSING'}] {item['name']}{version}")
        for action in result["install_actions"]:
            print(f"ACTION: {action}")
    return 1 if missing else 0


if __name__ == "__main__":
    raise SystemExit(main())
