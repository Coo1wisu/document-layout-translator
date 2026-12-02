#!/usr/bin/env python3
"""Render a translated overlay on scanned or image-based form pages."""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

try:
    from PIL import Image, ImageDraw, ImageFont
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


@dataclass(frozen=True)
class TextBlock:
    box: list[float]
    source: str
    text: str
    font: str
    size_px: float
    align: str = "center"
    valign: str = "middle"
    leading_px: float | None = None
    padding_px: float = 3.0
    mask: bool = True


def intersects(a: list[float], b: list[float]) -> bool:
    return not (a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1])


def parse_box(value: Any, label: str) -> list[float]:
    if not isinstance(value, list) or len(value) != 4:
        raise ValueError(f"{label} must be [left, top, right, bottom].")
    box = [float(item) for item in value]
    if box[0] >= box[2] or box[1] >= box[3]:
        raise ValueError(f"{label} has invalid dimensions: {box}")
    return box


def parse_horizontal(value: list[Any], x_range: list[float]) -> list[tuple[float, float, float]]:
    result = []
    for item in value:
        if isinstance(item, (int, float)):
            result.append((float(item), x_range[0], x_range[1]))
        else:
            if not isinstance(item, list) or len(item) != 3:
                raise ValueError("Horizontal grid entries must be y or [y, x0, x1].")
            result.append(tuple(float(part) for part in item))
    return result


def parse_manifest(data: dict[str, Any], manifest_dir: Path) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    if data.get("version") != 1:
        raise ValueError("Manifest version must be 1.")
    page_size = data.get("page_size_points")
    if not isinstance(page_size, list) or len(page_size) != 2:
        raise ValueError("page_size_points must contain [width, height].")
    fonts = data.get("fonts")
    if not isinstance(fonts, dict) or not fonts:
        raise ValueError("Manifest requires a non-empty fonts mapping.")
    for key, font in fonts.items():
        if not isinstance(font, dict) or not font.get("path"):
            raise ValueError(f"Font {key!r} requires a path.")
        path = Path(str(font["path"])).expanduser()
        if not path.is_file():
            raise ValueError(f"Font file not found: {path}")
        font["index"] = int(font.get("index", 0))

    pages = data.get("pages")
    if not isinstance(pages, list) or not pages:
        raise ValueError("Manifest requires at least one page.")

    parsed_pages = []
    for page_number, page in enumerate(pages, start=1):
        image_path = (manifest_dir / str(page["image"])).resolve()
        if not image_path.is_file():
            raise ValueError(f"Page image not found: {image_path}")
        width = float(page.get("coordinate_width") or Image.open(image_path).width)
        height = float(page.get("coordinate_height") or Image.open(image_path).height)
        protected = []
        for item in page.get("protected", []):
            protected.append(
                {
                    "label": str(item.get("label", "protected region")),
                    "box": parse_box(item.get("box"), "protected box"),
                }
            )
        clear = [parse_box(item, "clear box") for item in page.get("clear", [])]
        for clear_box in clear:
            for region in protected:
                if intersects(clear_box, region["box"]):
                    raise ValueError(
                        f"Clear box intersects protected region {region['label']!r}: {clear_box}"
                    )

        replacements = []
        for item in page.get("replacements", []):
            box = parse_box(item.get("box"), "replacement box")
            text = str(item.get("text", ""))
            mask = bool(item.get("mask", True))
            if mask and not text.strip():
                raise ValueError(
                    f"Page {page_number} replacement has mask=true but empty text; "
                    f"refusing to erase the source. box={box}. "
                    "Provide translated text or set mask=false."
                )
            if mask:
                for region in protected:
                    if intersects(box, region["box"]):
                        raise ValueError(
                            f"Page {page_number} replacement intersects protected region "
                            f"{region['label']!r}: {box}"
                        )
            font_key = str(item.get("font", "body"))
            if font_key not in fonts:
                raise ValueError(f"Unknown font key: {font_key}")
            replacements.append(
                TextBlock(
                    box=box,
                    source=str(item.get("source", "")),
                    text=text,
                    font=font_key,
                    size_px=float(item.get("size_px", 18)),
                    align=str(item.get("align", "center")),
                    valign=str(item.get("valign", "middle")),
                    leading_px=float(item["leading_px"]) if "leading_px" in item else None,
                    padding_px=float(item.get("padding_px", 3)),
                    mask=mask,
                )
            )

        grid = page.get("grid")
        if grid:
            x_range = [float(v) for v in grid.get("x_range", [0, width])]
            horizontal = parse_horizontal(grid.get("horizontal", []), x_range)
            vertical = [
                tuple(float(v) for v in item)
                for item in grid.get("vertical", [])
            ]
            grid = {
                "horizontal": horizontal,
                "vertical": vertical,
                "x_range": x_range,
                "erase_band_px": float(grid.get("erase_band_px", 6)),
                "line_width_px": float(grid.get("line_width_px", 2)),
                "min_row_padding_px": float(grid.get("min_row_padding_px", 0)),
                "color": tuple(int(v) for v in grid.get("color", [30, 30, 30])),
            }
        parsed_pages.append(
            {
                "image": image_path,
                "coordinate_width": width,
                "coordinate_height": height,
                "clear": clear,
                "protected": protected,
                "grid": grid,
                "replacements": replacements,
            }
        )
    return parsed_pages, {"page_size_points": page_size, "fonts": fonts}


def fit_font(
    draw: ImageDraw.ImageDraw,
    text: str,
    path: str,
    index: int,
    size_px: float,
    max_width: int,
    max_height: int,
    leading_px: float,
) -> tuple[ImageFont.FreeTypeFont, int]:
    size = max(1, round(size_px))
    while size > 1:
        font = ImageFont.truetype(path, size, index=index)
        boxes = [draw.textbbox((0, 0), line, font=font) for line in text.splitlines()]
        width = max(box[2] - box[0] for box in boxes)
        baseline_leading = round(leading_px * size / size_px)
        height = sum(box[3] - box[1] for box in boxes)
        height += max(0, len(boxes) - 1) * baseline_leading
        if width <= max_width and height <= max_height:
            return font, baseline_leading
        size -= 1
    return ImageFont.truetype(path, 1, index=index), 1


def draw_text(
    draw: ImageDraw.ImageDraw,
    item: TextBlock,
    font_info: dict[str, Any],
    scale_x: float,
    scale_y: float,
) -> tuple[float, float, float, float] | None:
    px = [
        round(item.box[0] * scale_x),
        round(item.box[1] * scale_y),
        round(item.box[2] * scale_x),
        round(item.box[3] * scale_y),
    ]
    if item.mask:
        draw.rectangle(px, fill=(255, 255, 255))
    if not item.text.strip():
        return None
    padding = round(item.padding_px * (scale_x + scale_y) / 2)
    max_width = max(1, px[2] - px[0] - 2 * padding)
    max_height = max(1, px[3] - px[1] - 2 * padding)
    leading = item.leading_px or item.size_px * 1.16
    font, actual_leading = fit_font(
        draw,
        item.text,
        str(Path(font_info["path"]).expanduser()),
        int(font_info["index"]),
        item.size_px * scale_y,
        max_width,
        max_height,
        leading * scale_y,
    )
    lines = item.text.splitlines()
    boxes = [draw.textbbox((0, 0), line, font=font) for line in lines]
    heights = [box[3] - box[1] for box in boxes]
    widths = [box[2] - box[0] for box in boxes]
    total_height = sum(heights) + max(0, len(lines) - 1) * actual_leading
    if item.valign == "top":
        cursor_y = px[1] + padding
    elif item.valign == "bottom":
        cursor_y = px[3] - padding - total_height
    else:
        cursor_y = px[1] + (px[3] - px[1] - total_height) / 2
    drawn_bounds: list[tuple[float, float, float, float]] = []
    for line, width, height, box in zip(lines, widths, heights, boxes):
        if item.align == "left":
            x = px[0] + padding - box[0]
        elif item.align == "right":
            x = px[2] - padding - width - box[0]
        else:
            x = px[0] + (px[2] - px[0] - width) / 2 - box[0]
        text_y = cursor_y - box[1]
        draw.text((x, text_y), line, font=font, fill=(25, 25, 25))
        drawn_bounds.append(
            (
                x + box[0],
                text_y + box[1],
                x + box[2],
                text_y + box[3],
            )
        )
        cursor_y += height + actual_leading
    return (
        min(bound[0] for bound in drawn_bounds) / scale_x,
        min(bound[1] for bound in drawn_bounds) / scale_y,
        max(bound[2] for bound in drawn_bounds) / scale_x,
        max(bound[3] for bound in drawn_bounds) / scale_y,
    )


def erase_grid(draw: ImageDraw.ImageDraw, grid: dict[str, Any], scale_x: float, scale_y: float) -> None:
    band_x = max(1, round(grid["erase_band_px"] * scale_x))
    band_y = max(1, round(grid["erase_band_px"] * scale_y))
    for y, start, end in grid["horizontal"]:
        py = round(y * scale_y)
        draw.rectangle(
            [round((start - grid["erase_band_px"]) * scale_x), py - band_y, round((end + grid["erase_band_px"]) * scale_x), py + band_y],
            fill="white",
        )
    for x, top, bottom in grid["vertical"]:
        px = round(x * scale_x)
        draw.rectangle(
            [px - band_x, round((top - grid["erase_band_px"]) * scale_y), px + band_x, round((bottom + grid["erase_band_px"]) * scale_y)],
            fill="white",
        )


def draw_grid(draw: ImageDraw.ImageDraw, grid: dict[str, Any], scale_x: float, scale_y: float) -> None:
    width_h = max(1, round(grid["line_width_px"] * scale_y))
    width_v = max(1, round(grid["line_width_px"] * scale_x))
    color = tuple(grid["color"])
    for y, start, end in grid["horizontal"]:
        py = round(y * scale_y)
        half = width_h // 2
        draw.rectangle([round(start * scale_x), py - half, round(end * scale_x), py - half + width_h - 1], fill=color)
    for x, top, bottom in grid["vertical"]:
        px = round(x * scale_x)
        half = width_v // 2
        draw.rectangle([px - half, round(top * scale_y), px - half + width_v - 1, round(bottom * scale_y)], fill=color)


def render_page(page: dict[str, Any], fonts: dict[str, Any]) -> tuple[Image.Image, list[str]]:
    image = Image.open(page["image"]).convert("RGB")
    scale_x = image.width / page["coordinate_width"]
    scale_y = image.height / page["coordinate_height"]
    draw = ImageDraw.Draw(image)
    for box in page["clear"]:
        draw.rectangle(
            [
                round(box[0] * scale_x),
                round(box[1] * scale_y),
                round(box[2] * scale_x),
                round(box[3] * scale_y),
            ],
            fill="white",
        )
    if page["grid"]:
        erase_grid(draw, page["grid"], scale_x, scale_y)
    text_bounds = []
    for item in page["replacements"]:
        bounds = draw_text(draw, item, fonts[item.font], scale_x, scale_y)
        if bounds is not None:
            text_bounds.append((item, bounds))
    if page["grid"]:
        draw_grid(draw, page["grid"], scale_x, scale_y)

    warnings = []
    grid = page["grid"]
    if grid and grid["min_row_padding_px"] > 0:
        for item, (_, text_top, _, text_bottom) in text_bounds:
            center_x = (item.box[0] + item.box[2]) / 2
            above = [
                y
                for y, start, end in grid["horizontal"]
                if start <= center_x <= end and y < text_top
            ]
            below = [
                y
                for y, start, end in grid["horizontal"]
                if start <= center_x <= end and y > text_bottom
            ]
            if above and below:
                top_gap = text_top - max(above)
                bottom_gap = min(below) - text_bottom
                minimum = grid["min_row_padding_px"]
                if top_gap < minimum or bottom_gap < minimum:
                    warnings.append(
                        f"Tight row fit for {item.source or item.text!r}: "
                        f"top={top_gap:.1f}px, bottom={bottom_gap:.1f}px, required={minimum:.1f}px"
                    )
    return image, warnings


def main() -> int:
    if sys.version_info < (3, 10):
        print("ERROR: Python 3.10 or newer is required.", file=sys.stderr)
        return 2
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--preview-png", type=Path)
    parser.add_argument("--overwrite", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--strict-layout", action="store_true")
    args = parser.parse_args()

    manifest_path = args.manifest.expanduser().resolve()
    output = args.output.expanduser().resolve()
    if not manifest_path.is_file():
        print(f"ERROR: manifest not found: {manifest_path}", file=sys.stderr)
        return 2
    if output.exists() and not args.overwrite and not args.dry_run:
        print(f"ERROR: output already exists: {output}", file=sys.stderr)
        return 2
    try:
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
        pages, config = parse_manifest(data, manifest_path.parent)
        rendered = [render_page(page, config["fonts"]) for page in pages]
        images = [image for image, _ in rendered]
        warnings = [warning for _, page_warnings in rendered for warning in page_warnings]
        if args.strict_layout and warnings:
            raise ValueError("Layout check failed: " + " | ".join(warnings))
        if args.dry_run:
            print(
                json.dumps(
                    {
                        "status": "valid",
                        "pages": len(pages),
                        "replacements": sum(len(page["replacements"]) for page in pages),
                        "warnings": warnings,
                        "output": str(output),
                    },
                    ensure_ascii=False,
                    indent=2,
                )
            )
            return 0
        output.parent.mkdir(parents=True, exist_ok=True)
        width, height = config["page_size_points"]
        pdf = canvas.Canvas(str(output), pagesize=(width, height), pageCompression=1)
        for index, image in enumerate(images):
            pdf.setPageSize((width, height))
            pdf.drawImage(
                ImageReader(image),
                0,
                0,
                width=width,
                height=height,
                preserveAspectRatio=False,
            )
            pdf.showPage()
            if args.preview_png:
                destination = args.preview_png
                if len(images) > 1:
                    destination = destination.with_name(f"{destination.stem}-{index + 1}{destination.suffix}")
                destination.parent.mkdir(parents=True, exist_ok=True)
                image.save(destination, dpi=(300, 300))
        pdf.save()
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    print(
        json.dumps(
            {
                "status": "created",
                "pages": len(pages),
                "replacements": sum(len(page["replacements"]) for page in pages),
                "warnings": warnings,
                "output": str(output),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
