#!/usr/bin/env python3
"""Create a draft overlay manifest from an editable PDF's text layer."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

try:
    import pdfplumber
except ImportError as exc:
    raise SystemExit("ERROR: pdfplumber is required.") from exc


def group_line(words: list[dict[str, object]], column_gap: float) -> list[list[dict[str, object]]]:
    chunks: list[list[dict[str, object]]] = []
    current: list[dict[str, object]] = []
    previous: dict[str, object] | None = None
    for word in words:
        if previous is not None and float(word["x0"]) - float(previous["x1"]) > column_gap:
            chunks.append(current)
            current = []
        current.append(word)
        previous = word
    if current:
        chunks.append(current)
    return chunks


def draft_page(page: object, index: int, column_gap: float, protect_images: bool) -> dict[str, object]:
    words = page.extract_words(
        x_tolerance=2,
        y_tolerance=2,
        keep_blank_chars=False,
        use_text_flow=False,
    )
    rows: list[list[dict[str, object]]] = []
    for word in sorted(words, key=lambda item: (float(item["top"]), float(item["x0"]))):
        if not rows or abs(float(word["top"]) - float(rows[-1][0]["top"])) > 2.5:
            rows.append([word])
        else:
            rows[-1].append(word)

    replacements = []
    for row in rows:
        row.sort(key=lambda item: float(item["x0"]))
        for chunk in group_line(row, column_gap):
            left = min(float(item["x0"]) for item in chunk)
            top = min(float(item["top"]) for item in chunk)
            right = max(float(item["x1"]) for item in chunk)
            bottom = max(float(item["bottom"]) for item in chunk)
            source = " ".join(str(item["text"]) for item in chunk).strip()
            if not source:
                continue
            replacements.append(
                {
                    "box": [
                        round(max(0, left - 1.5), 2),
                        round(max(0, top - 1.0), 2),
                        round(min(float(page.width), right + 1.5), 2),
                        round(min(float(page.height), bottom + 1.0), 2),
                    ],
                    "source": source,
                    "text": "",
                    "font": "body",
                    "size": round(max(5.0, (bottom - top) * 0.85), 2),
                    "align": "center",
                    "valign": "middle",
                }
            )

    protected = []
    if protect_images:
        for image in page.images:
            protected.append(
                {
                    "label": "source image",
                    "box": [
                        round(float(image["x0"]), 2),
                        round(float(image["top"]), 2),
                        round(float(image["x1"]), 2),
                        round(float(image["bottom"]), 2),
                    ],
                }
            )
    return {
        "index": index,
        "protected": protected,
        "replacements": replacements,
    }


def main() -> int:
    if sys.version_info < (3, 10):
        print("ERROR: Python 3.10 or newer is required.", file=sys.stderr)
        return 2
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--font-path", required=True, type=Path)
    parser.add_argument("--font-index", type=int, default=0)
    parser.add_argument("--column-gap", type=float, default=12.0)
    parser.add_argument("--protect-images", action="store_true")
    args = parser.parse_args()

    source = args.source.expanduser().resolve()
    output = args.output.expanduser().resolve()
    font_path = args.font_path.expanduser().resolve()
    if not source.is_file():
        print(f"ERROR: source not found: {source}", file=sys.stderr)
        return 2
    if not font_path.is_file():
        print(f"ERROR: font not found: {font_path}", file=sys.stderr)
        return 2

    with pdfplumber.open(source) as pdf:
        pages = [
            draft_page(page, index, args.column_gap, args.protect_images)
            for index, page in enumerate(pdf.pages)
        ]
    manifest = {
        "version": 1,
        "dpi": 300,
        "fonts": {
            "body": {
                "path": str(font_path),
                "index": args.font_index,
            }
        },
        "pages": pages,
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(
        json.dumps(
            {
                "status": "created",
                "pages": len(pages),
                "chunks": sum(len(page["replacements"]) for page in pages),
                "output": str(output),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
