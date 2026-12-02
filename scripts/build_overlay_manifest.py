#!/usr/bin/env python3
"""从文字层 PDF 生成覆盖清单骨架（按单元格合并 + 表格外行级补漏）。

用法：
    python build_overlay_manifest.py --pdf in.pdf --out manifest.json \
        --font <CJK font file> [--terms terms.json] [--max-cell-area 8000]

字体：
    --font 必须显式给出，或通过环境变量 DLT_CJK_FONT 提供；两者都拿不到、或给出
    的文件不存在时报错退出。脚本不再内置任何 Windows 字体路径。

行为：
  1. 用 pdfplumber 找到表格，面积不超过 --max-cell-area 的单元格各自成为一块；
     超过的多半是「被合并的大格」，交给行级碎片处理。
  2. 表格外的文字用 extract_pdf_text_chunks 的行级碎片补上。
  3. 遮罩内边距按 max(--padding, 0.25 × 字号) 推导，避免字形高于框时留残影；
  4. --terms 给出 JSON 映射（日文/英文 → 目标语言）时就填 text；
     没给或没命中的块 text 留空（不写回 source），由人工/agent 补，脚本不会替你猜。
  4. 存在未翻译块时清单顶层 status 为 incomplete，并列出 untranslated 数量与
     untranslated_ids；默认退出码为 1，加 --allow-incomplete 才允许退出码 0。

输出遵循 references/pdf-overlay-manifest.md 的 version 1 结构。已存在的 --out
默认拒绝覆盖，明确需要更新时加 --overwrite；写入使用临时文件 + 原子替换。

退出码：
  0  全部命中，或 --allow-incomplete 允许未完成草稿；
  1  存在未命中块且没有 --allow-incomplete；
  2  参数、字体或文件读写错误。
"""

import argparse
import json
import os
import re
import sys
import tempfile
from pathlib import Path

import pdfplumber


def resolve_font(cli_font: str | None) -> Path:
    """按 --font > DLT_CJK_FONT 的顺序解析字体路径，拿不到就报错。"""
    raw = cli_font or os.environ.get("DLT_CJK_FONT")
    if not raw:
        raise ValueError(
            "No CJK font configured. Pass --font PATH "
            '(for example --font "C:/Windows/Fonts/simsun.ttc") or set '
            "DLT_CJK_FONT to a font file that covers the target language."
        )
    path = Path(raw).expanduser()
    if not path.is_file():
        raise ValueError(
            f"CJK font not found: {path}. Pass --font PATH or set DLT_CJK_FONT "
            "to an existing font file."
        )
    return path.resolve()


def write_json_atomic(path: Path, payload: dict) -> None:
    """先写同目录临时文件，再用 os.replace 原子替换目标。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temp_name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(json.dumps(payload, ensure_ascii=False, indent=2))
        os.replace(temp_name, path)
    except BaseException:
        Path(temp_name).unlink(missing_ok=True)
        raise


def norm(text: str) -> str:
    """归一化：全角括号/破折号、多余空白，用于术语匹配。"""
    text = text.replace("\u3000", " ")
    text = text.replace("（", "(").replace("）", ")")
    text = text.replace("・", "·").replace("‑", "-").replace("−", "-")
    return " ".join(text.split())


def cell_text(page, cell):
    x0, top, x1, bottom = cell
    chars = [
        c
        for c in page.chars
        if x0 <= (c["x0"] + c["x1"]) / 2 <= x1 and top <= (c["top"] + c["bottom"]) / 2 <= bottom
    ]
    if not chars:
        return ""
    chars.sort(key=lambda c: (round(c["top"], 1), c["x0"]))
    return "".join(c["text"] for c in chars).strip()


def fit_size(width: float, height: float, text: str) -> float:
    """在 8–10pt 之间取能放下的一档；窄格允许降到 6.8pt。"""
    longest = max((len(line) for line in text.split("\n")), default=1)
    by_width = (width - 3) / max(1, min(longest, 8))
    by_height = (height - 2) / (1.15 * max(1, len(text.split("\n"))))
    size = min(10.0, by_width, by_height)
    floor = 6.8 if width < 42 else 8.0
    return round(max(floor, size), 1)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pdf", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--font", help="CJK font file; defaults to the DLT_CJK_FONT environment variable")
    ap.add_argument("--terms", help="JSON: {\"原文\": \"译文\"}")
    ap.add_argument("--max-cell-area", type=float, default=8000.0)
    ap.add_argument("--dpi", type=int, default=300)
    ap.add_argument("--padding", type=float, default=1.0)
    ap.add_argument("--overwrite", action="store_true", help="Replace an existing --out file")
    ap.add_argument(
        "--allow-incomplete",
        action="store_true",
        help="Exit 0 even when some replacements are untranslated (text stays empty)",
    )
    args = ap.parse_args()

    out_path = Path(args.out).expanduser()
    if out_path.exists() and not args.overwrite:
        print(
            f"ERROR: Output already exists: {out_path}. Pass --overwrite to replace it.",
            file=sys.stderr,
        )
        return 2

    try:
        font_path = resolve_font(args.font)
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    pdf_path = Path(args.pdf).expanduser()
    if not pdf_path.is_file():
        print(f"ERROR: Source PDF not found: {pdf_path}", file=sys.stderr)
        return 2

    terms = {}
    if args.terms:
        try:
            raw = json.loads(Path(args.terms).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            print(f"ERROR: Cannot read terms file: {exc}", file=sys.stderr)
            return 2
        if not isinstance(raw, dict):
            print(
                "ERROR: --terms must be a JSON object mapping source text to translations.",
                file=sys.stderr,
            )
            return 2
        terms = {k: v for k, v in raw.items()}
    term_norm = {norm(k): v for k, v in terms.items()}

    def lookup(text: str):
        return terms.get(text) or term_norm.get(norm(text))

    pages_out = []
    stats = {"cells": 0, "lines": 0, "untranslated": 0, "untranslated_ids": []}

    with pdfplumber.open(pdf_path) as pdf:
        for index, page in enumerate(pdf.pages):
            replacements = []
            covered = []

            def add_replacement(box, width, height, source, align):
                raw_translated = lookup(source)
                translated = str(raw_translated) if raw_translated else ""
                item_id = f"p{index}-r{len(replacements) + 1}"
                size = fit_size(width, height, translated or source)
                if not translated:
                    stats["untranslated"] += 1
                    stats["untranslated_ids"].append(item_id)
                replacements.append(
                    {
                        "id": item_id,
                        "box": box,
                        "source": source,
                        "text": translated,
                        "font": "body",
                        "size": size,
                        "align": align,
                        "valign": "middle",
                        "mask": True,
                        "padding": max(args.padding, round(size * 0.25, 2)),
                    }
                )

            for table in page.find_tables():
                for row in table.rows:
                    for cell in row.cells:
                        if cell is None:
                            continue
                        x0, top, x1, bottom = cell
                        if (x1 - x0) * (bottom - top) > args.max_cell_area:
                            continue
                        source = cell_text(page, cell)
                        if not source:
                            continue
                        covered.append(cell)
                        add_replacement(
                            [
                                round(x0 + 1, 1),
                                round(top + 1, 1),
                                round(x1 - 1, 1),
                                round(bottom - 1, 1),
                            ],
                            x1 - x0,
                            bottom - top,
                            source,
                            "center",
                        )
                        stats["cells"] += 1

            # 表格外：按行收集文字（同一 y、相邻 x 合并）
            outside = {}
            for ch in page.chars:
                cx = (ch["x0"] + ch["x1"]) / 2
                cy = (ch["top"] + ch["bottom"]) / 2
                if any(c[0] - 1 <= cx <= c[2] + 1 and c[1] - 1 <= cy <= c[3] + 1 for c in covered):
                    continue
                outside.setdefault(round(cy, 0), []).append(ch)

            for _y, chars in sorted(outside.items()):
                chars.sort(key=lambda c: c["x0"])
                text = "".join(c["text"] for c in chars).strip()
                if not text:
                    continue
                box = [
                    round(min(c["x0"] for c in chars), 1),
                    round(min(c["top"] for c in chars), 1),
                    round(max(c["x1"] for c in chars), 1),
                    round(max(c["bottom"] for c in chars), 1),
                ]
                add_replacement(box, box[2] - box[0], box[3] - box[1], text, "left")
                stats["lines"] += 1

            # 图版对象（印章、签名、Logo）默认保护
            protected = [
                {"label": f"image {i}", "box": [round(v, 1) for v in (img["x0"], img["top"], img["x1"], img["bottom"])]}
                for i, img in enumerate(page.images, 1)
            ]

            pages_out.append({"index": index, "protected": protected, "replacements": replacements})

    incomplete = stats["untranslated"] > 0
    manifest = {
        "version": 1,
        "status": "incomplete" if incomplete else "ok",
        "dpi": args.dpi,
        "untranslated": stats["untranslated"],
        "untranslated_ids": stats["untranslated_ids"],
        "fonts": {"body": {"path": str(font_path), "index": 0}},
        "pages": pages_out,
    }
    write_json_atomic(out_path, manifest)

    print(
        json.dumps(
            {
                "status": manifest["status"],
                "pages": len(pages_out),
                "cells": stats["cells"],
                "lines": stats["lines"],
                "untranslated": stats["untranslated"],
                "untranslated_ids": stats["untranslated_ids"],
                "output": args.out,
            },
            ensure_ascii=False,
        )
    )
    if incomplete and not args.allow_incomplete:
        print(
            f"ERROR: {stats['untranslated']} replacement(s) have no translation. "
            f"Draft written with empty text to {out_path}. Fill the text fields, then "
            f"re-run without --allow-incomplete once the draft is complete.",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
