#!/usr/bin/env python3
"""Apply a validated translation manifest to a text-layer PDF.

Fonts come from the manifest's ``fonts`` mapping. Pass ``--font PATH`` (or set
``DLT_CJK_FONT``) to override that mapping with one CJK font file; no platform
font path is assumed. An empty replacement text combined with ``mask: true`` is
rejected because it would erase the source text without drawing anything.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any

try:
    from PIL import Image, ImageDraw, ImageFont
    from pypdf import PdfReader, PdfWriter
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfgen import canvas
except ImportError as exc:
    print(
        f"ERROR: Missing Python dependency {exc.name!r}. "
        f"Run: {sys.executable} -m pip install -r "
        f"{Path(__file__).resolve().parent.parent / 'requirements.txt'}",
        file=sys.stderr,
    )
    raise SystemExit(2) from exc


def fail(message: str) -> int:
    print(f"ERROR: {message}", file=sys.stderr)
    return 2


def resolve_font_override(cli_font: str | None) -> Path | None:
    """--font > DLT_CJK_FONT；都没给时返回 None，继续使用清单里的字体。"""
    candidate = cli_font or os.environ.get("DLT_CJK_FONT")
    if not candidate:
        return None
    path = Path(candidate).expanduser()
    if not path.is_file():
        raise ValueError(
            f"CJK font not found: {path}. Pass --font PATH or set DLT_CJK_FONT "
            "to an existing font file."
        )
    return path.resolve()


def intersects(a: list[float], b: list[float]) -> bool:
    return not (a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1])


@dataclass(frozen=True)
class Replacement:
    page_index: int
    box: list[float]
    text: str
    font: str
    size: float
    align: str = "center"
    valign: str = "middle"
    leading: float | None = None
    padding: float = 1.0
    mask: bool = True


def parse_manifest(
    data: dict[str, Any],
    page_count: int,
    allow_protected_overlap: bool = False,
    font_override: Path | None = None,
) -> tuple[int, dict[str, Any], list[Replacement]]:
    if data.get("version") != 1:
        raise ValueError("Manifest version must be 1.")
    dpi = int(data.get("dpi", 300))
    if dpi < 120 or dpi > 1200:
        raise ValueError("dpi must be between 120 and 1200.")

    fonts = data.get("fonts")
    if font_override is not None:
        if not isinstance(fonts, dict) or not fonts:
            fonts = {"body": {"path": str(font_override), "index": 0}}
        else:
            for item in fonts.values():
                if isinstance(item, dict):
                    item["path"] = str(font_override)
                    item["index"] = 0
        data["fonts"] = fonts
    if not isinstance(fonts, dict) or not fonts:
        raise ValueError(
            "Manifest requires a non-empty fonts mapping. Pass --font PATH or set "
            "DLT_CJK_FONT to a font file."
        )
    for key, item in fonts.items():
        if not isinstance(item, dict) or not item.get("path"):
            raise ValueError(f"Font {key!r} requires a path.")
        font_path = Path(str(item["path"])).expanduser()
        if not font_path.is_file():
            raise ValueError(
                f"Font file not found: {font_path}. Pass --font PATH or set "
                "DLT_CJK_FONT to an existing font file."
            )
        item["index"] = int(item.get("index", 0))

    pages = data.get("pages")
    if not isinstance(pages, list) or not pages:
        raise ValueError("Manifest requires at least one page entry.")

    by_page: dict[int, dict[str, Any]] = {}
    replacements: list[Replacement] = []
    for page in pages:
        index = int(page["index"])
        if index < 0 or index >= page_count:
            raise ValueError(f"Page index out of range: {index}")
        if index in by_page:
            raise ValueError(f"Duplicate page entry: {index}")
        by_page[index] = page

        protected = page.get("protected", [])
        for item in protected:
            box = item.get("box")
            if not isinstance(box, list) or len(box) != 4:
                raise ValueError(f"Invalid protected box on page {index}.")

        for item in page.get("replacements", []):
            box = item.get("box")
            if not isinstance(box, list) or len(box) != 4:
                raise ValueError(f"Invalid replacement box on page {index}.")
            if box[0] >= box[2] or box[1] >= box[3]:
                raise ValueError(f"Invalid replacement dimensions on page {index}: {box}")
            text = str(item.get("text", ""))
            mask = bool(item.get("mask", True))
            if mask and not text.strip():
                raise ValueError(
                    f"Page {index + 1} (manifest index {index}) replacement has mask=true "
                    f"but empty text; refusing to erase the source. box={box}. "
                    "Provide translated text or set mask=false."
                )
            if mask and not allow_protected_overlap:
                for pr in protected:
                    if intersects(box, pr["box"]):
                        raise ValueError(
                            f"Replacement on page {index} overlaps protected region "
                            f"{pr.get('label', '')!r}: {box}"
                        )
            font_key = str(item.get("font", "body"))
            if font_key not in fonts:
                raise ValueError(f"Unknown font key {font_key!r} on page {index}.")
            replacements.append(
                Replacement(
                    page_index=index,
                    box=[float(value) for value in box],
                    text=text,
                    font=font_key,
                    size=float(item.get("size", 10)),
                    align=str(item.get("align", "center")),
                    valign=str(item.get("valign", "middle")),
                    leading=float(item["leading"]) if "leading" in item else None,
                    padding=float(item.get("padding", 1.0)),
                    mask=mask,
                )
            )
    data["_pages_by_index"] = by_page
    data["_replacements"] = replacements
    return dpi, data, replacements


def fit_font(
    draw: ImageDraw.ImageDraw,
    lines: list[str],
    font_path: str,
    font_index: int,
    point_size: float,
    max_width: int,
    max_height: int,
    scale: float,
    leading_pt: float,
) -> tuple[ImageFont.FreeTypeFont, int]:
    pixel_size = max(1, round(point_size * scale))
    while pixel_size > 1:
        font = ImageFont.truetype(font_path, pixel_size, index=font_index)
        boxes = [draw.textbbox((0, 0), line, font=font) for line in lines]
        width = max(box[2] - box[0] for box in boxes)
        leading = round(leading_pt * scale * pixel_size / (point_size * scale))
        height = sum(box[3] - box[1] for box in boxes) + max(0, len(lines) - 1) * leading
        if width <= max_width and height <= max_height:
            return font, leading
        pixel_size -= 1
    return ImageFont.truetype(font_path, 1, index=font_index), 1


def draw_replacement(
    image: Image.Image,
    draw: ImageDraw.ImageDraw,
    item: Replacement,
    fonts: dict[str, dict[str, Any]],
    scale_x: float,
    scale_y: float,
) -> None:
    left, top, right, bottom = item.box
    px = [
        round(left * scale_x),
        round(top * scale_y),
        round(right * scale_x),
        round(bottom * scale_y),
    ]
    if item.mask:
        draw.rectangle(px, fill=(255, 255, 255, 255))
    if not item.text.strip():
        return

    font_info = fonts[item.font]
    lines = item.text.splitlines()
    padding_px = round(item.padding * scale_x)
    max_width = max(1, px[2] - px[0] - 2 * padding_px)
    max_height = max(1, px[3] - px[1] - 2 * padding_px)
    leading_pt = item.leading or item.size * 1.12
    font, leading = fit_font(
        draw,
        lines,
        str(Path(font_info["path"]).expanduser()),
        int(font_info["index"]),
        item.size,
        max_width,
        max_height,
        scale_x,
        leading_pt,
    )
    boxes = [draw.textbbox((0, 0), line, font=font) for line in lines]
    widths = [box[2] - box[0] for box in boxes]
    heights = [box[3] - box[1] for box in boxes]
    total_height = sum(heights) + max(0, len(lines) - 1) * leading
    if item.valign == "top":
        cursor_y = px[1] + padding_px
    elif item.valign == "bottom":
        cursor_y = px[3] - padding_px - total_height
    else:
        cursor_y = px[1] + (px[3] - px[1] - total_height) / 2

    for line, width, height, box in zip(lines, widths, heights, boxes):
        if item.align == "left":
            x = px[0] + padding_px - box[0]
        elif item.align == "right":
            x = px[2] - padding_px - width - box[0]
        else:
            x = px[0] + (px[2] - px[0] - width) / 2 - box[0]
        draw.text((x, cursor_y - box[1]), line, font=font, fill=(17, 17, 17, 255))
        cursor_y += height + leading


def merge_intervals(segments: list[tuple[float, float]], gap: float = 0.5) -> list[tuple[float, float]]:
    if not segments:
        return []
    merged: list[list[float]] = []
    for start, end in sorted(segments):
        if merged and start <= merged[-1][1] + gap:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    return [(start, end) for start, end in merged]


def extract_grid(pdf_path: Path, page_index: int) -> tuple[list[tuple[float, float, float]], list[tuple[float, float, float]]]:
    try:
        import pdfplumber
    except ImportError as exc:
        raise RuntimeError("pdfplumber is required when normalize_grid is enabled.") from exc
    horizontal: dict[float, list[tuple[float, float]]] = defaultdict(list)
    vertical: dict[float, list[tuple[float, float]]] = defaultdict(list)
    with pdfplumber.open(pdf_path) as pdf:
        page = pdf.pages[page_index]
        for rect in page.rects:
            width = float(rect["x1"]) - float(rect["x0"])
            height = float(rect["bottom"]) - float(rect["top"])
            if height <= 1.2 and width > 1:
                key = round((float(rect["top"]) + float(rect["bottom"])) / 2, 1)
                horizontal[key].append((float(rect["x0"]), float(rect["x1"])))
            elif width <= 1.2 and height > 1:
                key = round((float(rect["x0"]) + float(rect["x1"])) / 2, 1)
                vertical[key].append((float(rect["top"]), float(rect["bottom"])))
    return (
        [(y, a, b) for y, values in horizontal.items() for a, b in merge_intervals(values)],
        [(x, a, b) for x, values in vertical.items() for a, b in merge_intervals(values)],
    )


def draw_grid(
    pdf_path: Path,
    page_index: int,
    image: Image.Image,
    config: dict[str, Any],
) -> None:
    if not config.get("enabled", False):
        return
    scale_x = image.width / float(config["_page_width"])
    scale_y = image.height / float(config["_page_height"])
    thickness = max(1, round(float(config.get("line_width_pt", 0.8)) * scale_y))
    draw = ImageDraw.Draw(image)
    horizontal, vertical = extract_grid(pdf_path, page_index)
    for y, x0, x1 in horizontal:
        center = round(y * scale_y)
        half = thickness // 2
        draw.rectangle(
            [round(x0 * scale_x), center - half, round(x1 * scale_x), center - half + thickness - 1],
            fill=(0, 0, 0, 255),
        )
    for x, y0, y1 in vertical:
        center = round(x * scale_x)
        half = thickness // 2
        draw.rectangle(
            [center - half, round(y0 * scale_y), center - half + thickness - 1, round(y1 * scale_y)],
            fill=(0, 0, 0, 255),
        )


def render_pages(
    source: Path,
    manifest: dict[str, Any],
    dpi: int,
    reader: PdfReader,
) -> list[Image.Image]:
    pages_by_index = manifest["_pages_by_index"]
    replacements_by_page: dict[int, list[Replacement]] = defaultdict(list)
    for replacement in manifest["_replacements"]:
        replacements_by_page[replacement.page_index].append(replacement)

    images: list[Image.Image] = []
    for index, page in enumerate(reader.pages):
        width = float(page.mediabox.width)
        height = float(page.mediabox.height)
        image = Image.new(
            "RGBA",
            (round(width * dpi / 72), round(height * dpi / 72)),
            (255, 255, 255, 0),
        )
        draw = ImageDraw.Draw(image)
        for replacement in replacements_by_page[index]:
            draw_replacement(
                image,
                draw,
                replacement,
                manifest["fonts"],
                image.width / width,
                image.height / height,
            )
        page_config = pages_by_index.get(index, {})
        grid_config = dict(page_config.get("normalize_grid", {}))
        grid_config["_page_width"] = width
        grid_config["_page_height"] = height
        draw_grid(source, index, image, grid_config)
        images.append(image)
    return images


def main() -> int:
    if sys.version_info < (3, 10):
        return fail("Python 3.10 or newer is required.")

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, type=Path)
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument(
        "--font",
        type=Path,
        help="CJK font file overriding the manifest fonts; defaults to the DLT_CJK_FONT environment variable",
    )
    parser.add_argument("--overwrite", action="store_true")
    parser.add_argument("--allow-protected-overlap", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    try:
        font_override = resolve_font_override(str(args.font) if args.font else None)
    except ValueError as exc:
        return fail(str(exc))

    source = args.source.expanduser().resolve()
    manifest_path = args.manifest.expanduser().resolve()
    output = args.output.expanduser().resolve()
    if not source.is_file():
        return fail(f"Source PDF not found: {source}")
    if not manifest_path.is_file():
        return fail(f"Manifest not found: {manifest_path}")
    if source == output:
        return fail("Output must not overwrite the source file.")
    if output.exists() and not args.overwrite and not args.dry_run:
        return fail(f"Output already exists: {output}")

    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        reader = PdfReader(str(source))
        if reader.is_encrypted:
            return fail("Encrypted PDFs must be decrypted before translation.")
        rotated = [i for i, page in enumerate(reader.pages) if int(page.rotation or 0) != 0]
        if rotated:
            return fail(f"Rotated pages require a dedicated adapter: {rotated}")
        dpi, manifest, replacements = parse_manifest(
            manifest,
            len(reader.pages),
            allow_protected_overlap=args.allow_protected_overlap,
            font_override=font_override,
        )
        if args.dry_run:
            print(
                json.dumps(
                    {
                        "status": "valid",
                        "pages": len(reader.pages),
                        "replacements": len(replacements),
                        "output": str(output),
                    },
                    ensure_ascii=False,
                    indent=2,
                )
            )
            return 0

        images = render_pages(source, manifest, dpi, reader)
        with tempfile.TemporaryDirectory(prefix="layout-translation-") as temp_dir:
            overlay_path = Path(temp_dir) / "overlay.pdf"
            canvas_doc = canvas.Canvas(str(overlay_path), pageCompression=1)
            for page, image in zip(reader.pages, images):
                width = float(page.mediabox.width)
                height = float(page.mediabox.height)
                canvas_doc.setPageSize((width, height))
                canvas_doc.drawImage(
                    ImageReader(image),
                    0,
                    0,
                    width=width,
                    height=height,
                    preserveAspectRatio=False,
                    mask="auto",
                )
                canvas_doc.showPage()
            canvas_doc.save()

            overlay_reader = PdfReader(str(overlay_path))
            writer = PdfWriter()
            for source_page, overlay_page in zip(reader.pages, overlay_reader.pages):
                source_page.merge_page(overlay_page, over=True)
                writer.add_page(source_page)
            output.parent.mkdir(parents=True, exist_ok=True)
            with output.open("wb") as stream:
                writer.write(stream)
    except Exception as exc:
        return fail(str(exc))

    print(
        json.dumps(
            {
                "status": "created",
                "pages": len(reader.pages),
                "replacements": len(replacements),
                "output": str(output),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

