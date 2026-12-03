#!/usr/bin/env python3
"""把译文安全写回 DOCX。

模式：
    auto     单语种默认替换；结构上确实是多语种对照时改为段后追加
    append   保留原文，并在每段后插入独立译文段
    replace  只用译文替换原文

译文文件每行：段落序号<TAB>译文；序号与文档正文中 w:p 的顺序一致。
"""

from __future__ import annotations

import argparse
import copy
import os
import re
import sys
import tempfile
from collections import Counter
from pathlib import Path

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

XML_SPACE = "{http://www.w3.org/XML/1998/namespace}space"

VIET = re.compile(r"[ăâđêôơưĂÂĐÊÔƠƯàáảãạằắẳẵặầấẩẫậèéẻẽẹềếểễệìíỉĩịòóỏõọồốổỗộờớởỡợùúủũụừứửữựỳýỷỹỵ]")
HAN = re.compile(r"[\u3400-\u9fff]")
KANA = re.compile(r"[\u3040-\u30ff]")
HANGUL = re.compile(r"[\uac00-\ud7af]")
ARABIC = re.compile(r"[\u0600-\u06ff]")
CYRILLIC = re.compile(r"[\u0400-\u04ff]")
LATIN = re.compile(r"[A-Za-z]")


def language_counts(text: str) -> Counter:
    counts = Counter()
    if VIET.search(text):
        counts["vi"] = len(LATIN.findall(text)) + len(VIET.findall(text))
    if KANA.search(text):
        counts["ja"] = len(KANA.findall(text))
    elif HAN.search(text):
        counts["zh"] = len(HAN.findall(text))
    if HANGUL.search(text):
        counts["ko"] = len(HANGUL.findall(text))
    if ARABIC.search(text):
        counts["ar"] = len(ARABIC.findall(text))
    if CYRILLIC.search(text):
        counts["cyrl"] = len(CYRILLIC.findall(text))
    if LATIN.search(text) and not VIET.search(text):
        counts["latin"] = len(LATIN.findall(text))
    return counts


def looks_multilingual(texts: list[str]) -> bool:
    """避免把公司名、编号等少量外语误判成整份对照文件。"""
    totals = Counter()
    paragraphs = Counter()
    for text in texts:
        if not text.strip():
            continue
        for language, count in language_counts(text).items():
            totals[language] += count
            paragraphs[language] += 1
    substantial = [
        language
        for language, total in totals.items()
        if total >= 20 and paragraphs[language] >= 2
    ]
    return len(substantial) >= 2


def read_map(path: str) -> dict[int, str]:
    table: dict[int, str] = {}
    with open(path, encoding="utf-8") as fh:
        for line_number, line in enumerate(fh, 1):
            if not line.strip():
                continue
            raw_index, separator, text = line.rstrip("\r\n").partition("\t")
            if not separator:
                raise ValueError(f"映射第 {line_number} 行缺少制表符")
            try:
                index = int(raw_index.strip())
            except ValueError as exc:
                raise ValueError(f"映射第 {line_number} 行序号不是整数：{raw_index!r}") from exc
            if index < 0:
                raise ValueError(f"映射第 {line_number} 行序号不能为负数")
            if index in table:
                raise ValueError(f"映射序号重复：{index}")
            translation = text.strip()
            if not translation:
                raise ValueError(f"映射序号 {index} 的译文为空")
            table[index] = translation
    return table


def _source_rpr(paragraph):
    for run in paragraph.findall(".//" + qn("w:r")):
        rpr = run.find(qn("w:rPr"))
        if rpr is not None:
            return copy.deepcopy(rpr)
    return None


def _apply_font(rpr, font_name: str | None) -> None:
    if not font_name:
        return
    fonts = rpr.find(qn("w:rFonts"))
    if fonts is None:
        fonts = OxmlElement("w:rFonts")
        rpr.insert(0, fonts)
    for attribute in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
        fonts.set(qn(attribute), font_name)


def _translation_run(paragraph, text: str, font_name: str | None):
    run = OxmlElement("w:r")
    rpr = _source_rpr(paragraph)
    if rpr is not None:
        _apply_font(rpr, font_name)
        run.append(rpr)
    elif font_name:
        rpr = OxmlElement("w:rPr")
        _apply_font(rpr, font_name)
        run.append(rpr)
    node = OxmlElement("w:t")
    node.set(XML_SPACE, "preserve")
    node.text = text
    run.append(node)
    return run


def _clone_ppr(paragraph):
    ppr = paragraph.find(qn("w:pPr"))
    if ppr is None:
        return None
    cloned = copy.deepcopy(ppr)
    section = cloned.find(qn("w:sectPr"))
    if section is not None:
        cloned.remove(section)
    return cloned


def _disable_numbering(ppr) -> None:
    """既清直接编号，也用 numId=0 阻止段落样式继续生成新编号。"""
    numpr = ppr.find(qn("w:numPr"))
    if numpr is None:
        numpr = OxmlElement("w:numPr")
        pstyle = ppr.find(qn("w:pStyle"))
        ppr.insert(1 if pstyle is not None else 0, numpr)
    for child in list(numpr):
        numpr.remove(child)
    ilvl = OxmlElement("w:ilvl")
    ilvl.set(qn("w:val"), "0")
    num_id = OxmlElement("w:numId")
    num_id.set(qn("w:val"), "0")
    numpr.extend([ilvl, num_id])


def translation_paragraph(paragraph, text: str, font_name: str | None):
    clone = OxmlElement("w:p")
    ppr = _clone_ppr(paragraph)
    if ppr is not None:
        _disable_numbering(ppr)
        clone.append(ppr)
    clone.append(_translation_run(paragraph, text, font_name))
    return clone


def replace_paragraph(paragraph, text: str, font_name: str | None) -> None:
    run = _translation_run(paragraph, text, font_name)
    ppr = paragraph.find(qn("w:pPr"))
    for child in list(paragraph):
        if child is not ppr:
            paragraph.remove(child)
    paragraph.append(run)


def detect_font_name(text: str, requested: str) -> tuple[str | None, str]:
    if requested == "source":
        return None, "保留源字体"
    if requested != "auto":
        return requested, "命令行指定"
    if not re.search(r"[\u0600-\u06ff\u0400-\u04ff\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]", text):
        return None, "保留源字体（拉丁文字）"

    try:
        import detect_fonts

        recommended = detect_fonts.recommend_for_text(text)
    except Exception as exc:  # noqa: BLE001 - detection is best-effort
        print(f"WARNING: 字体自动检测失败，将保留源字体：{exc}", file=sys.stderr)
        return None, "保留源字体"

    if recommended and recommended.get("family"):
        return str(recommended["family"]), f"自动检测：{recommended['path']}"
    print("WARNING: 没有字体完整覆盖目标文本，将保留源字体。", file=sys.stderr)
    return None, "保留源字体"


def save_atomic(doc, output: Path, overwrite: bool) -> None:
    if not output.parent.is_dir():
        raise ValueError(f"输出目录不存在：{output.parent}")
    if output.exists() and not overwrite:
        raise ValueError(f"输出已存在，如需覆盖请加 --overwrite：{output}")
    fd, temp_name = tempfile.mkstemp(prefix=f".{output.name}.", suffix=".tmp", dir=output.parent)
    os.close(fd)
    temp_path = Path(temp_name)
    try:
        doc.save(str(temp_path))
        os.replace(temp_path, output)
    finally:
        if temp_path.exists():
            temp_path.unlink()


def run(args) -> int:
    source = Path(args.docx).expanduser().resolve()
    output = Path(args.out).expanduser().resolve()
    if source == output:
        raise ValueError("--out 不能与源文件相同")
    if not source.is_file():
        raise ValueError(f"源文件不存在：{source}")

    mapping = read_map(args.map)
    doc = Document(str(source))
    paras = list(doc.element.body.findall(".//" + qn("w:p")))
    invalid = sorted(index for index in mapping if index >= len(paras))
    if invalid:
        raise ValueError(f"映射序号超出正文段落范围：{invalid[:10]}")
    if not args.allow_partial_map:
        missing = [
            index
            for index, paragraph in enumerate(paras)
            if "".join(node.text or "" for node in paragraph.findall(".//" + qn("w:t"))).strip()
            and index not in mapping
        ]
        if missing:
            raise ValueError(f"以下非空段落缺少映射：{missing[:20]}")

    mode = args.mode
    if mode == "auto":
        texts = ["".join(n.text or "" for n in p.findall(".//" + qn("w:t"))) for p in paras]
        mode = "append" if looks_multilingual(texts) else "replace"

    target_text = "\n".join(mapping.values())
    font_name, font_source = detect_font_name(target_text, args.font)

    applied = 0
    skipped_identical = 0
    for index, paragraph in enumerate(paras):
        translation = mapping.get(index)
        if translation is None:
            continue
        original = "".join(node.text or "" for node in paragraph.findall(".//" + qn("w:t"))).strip()
        if mode == "append" and original and translation == original:
            skipped_identical += 1
            continue
        if mode == "replace":
            replace_paragraph(paragraph, translation, font_name)
        else:
            paragraph.addnext(translation_paragraph(paragraph, translation, font_name))
        applied += 1

    save_atomic(doc, output, args.overwrite)
    print(
        f"mode={mode} applied={applied} skipped_identical={skipped_identical} "
        f"font={font_source} output={output}"
    )
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="安全地把译文写回 DOCX")
    ap.add_argument("--docx", required=True)
    ap.add_argument("--map", required=True, help="TSV：段落序号<TAB>译文")
    ap.add_argument("--out", required=True)
    ap.add_argument("--mode", choices=["auto", "append", "replace"], default="auto")
    ap.add_argument(
        "--font",
        default="auto",
        help="auto 自动检测；source 保留源字体；也可传 Word 字体族名称",
    )
    ap.add_argument("--allow-partial-map", action="store_true", help="允许只翻译部分非空段落")
    ap.add_argument("--overwrite", action="store_true", help="允许覆盖已存在的输出文件")
    args = ap.parse_args(argv)
    try:
        return run(args)
    except Exception as exc:  # noqa: BLE001
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
