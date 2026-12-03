#!/usr/bin/env python3
"""交付前体检。

支持：
    C1 RTF/控制符残留        C2 外部来源痕迹        C3 字体名混入正文
    C4 连续重复段落          C5 重复句子            C6 数字 token 差异
    C7 非目标语言段落被改动  C8 漏译                C9 页面尺寸差异

`--layout append` 会先对齐“源段 + 译文段”的追加结构，避免把原文数字和
保留语言段落误报为体检错误。
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

RTF = re.compile(r"\\[a-z]{1,10}\d*|\\u[0-9a-fA-F]{4}")
SOURCE_MARKS = re.compile(r"维基|Wikipedia|原始内容存档|存档于|Retrieved|https?://|参考文献")
FONT_NAMES = re.compile(
    r"宋体|黑体|仿宋|楷体|微软雅黑|SimSun|SimHei|Microsoft YaHei|PingFang|Songti|Heiti|Noto Sans|Noto Serif",
    re.I,
)
DIGITS = re.compile(r"\d[\d,]*\.?\d+|\d[\d,]*")
TOKEN_ARTIFACTS = re.compile(r"[\u2581\u0120]|<0x[0-9A-Fa-f]{2,}>")
PLACEHOLDERS = re.compile(r"〔[^〕]{0,40}核对[^〕]{0,40}〕|TODO|TBD|待补充|待核对|XXX+")
VIET = re.compile(r"[ăâđêôơưĂÂĐÊÔƠƯàáảãạằắẳẵặầấẩẫậèéẻẽẹềếểễệìíỉĩịòóỏõọồốổỗộờớởỡợùúủũụừứửữựỳýỷỹỵ]")
HAN = re.compile(r"[\u3400-\u9fff]")
KANA = re.compile(r"[\u3040-\u30ff]")
LATIN = re.compile(r"[A-Za-z]")
SENTENCE_SPLIT = re.compile(r"(?<=[。！？；.!?;])\s*")


def read_docx(path: Path) -> list[str]:
    from docx import Document
    from docx.oxml.ns import qn

    doc = Document(str(path))
    out = []
    for paragraph in doc.element.body.findall(".//" + qn("w:p")):
        out.append("".join(node.text or "" for node in paragraph.findall(".//" + qn("w:t"))).strip())
    return out


def read_text(path: Path) -> list[str]:
    return [line.strip() for line in path.read_text(encoding="utf-8").splitlines()]


def read_pdf(path: Path) -> list[str]:
    from pypdf import PdfReader

    reader = PdfReader(str(path))
    return [(page.extract_text() or "").strip() for page in reader.pages]


def load(path: Path) -> list[str]:
    suffix = path.suffix.lower()
    if suffix == ".docx":
        return read_docx(path)
    if suffix == ".pdf":
        return read_pdf(path)
    return read_text(path)


def document_shape(path: Path) -> dict | None:
    suffix = path.suffix.lower()
    if suffix == ".docx":
        from docx import Document

        doc = Document(str(path))
        sizes = sorted(
            {
                (
                    round(section.page_width / 914400 * 72, 2),
                    round(section.page_height / 914400 * 72, 2),
                )
                for section in doc.sections
                if section.page_width and section.page_height
            }
        )
        return {"kind": "docx", "pages": None, "sizes": sizes}
    if suffix == ".pdf":
        from pypdf import PdfReader

        reader = PdfReader(str(path))
        sizes = sorted(
            {
                (round(float(page.mediabox.width), 2), round(float(page.mediabox.height), 2))
                for page in reader.pages
            }
        )
        return {"kind": "pdf", "pages": len(reader.pages), "sizes": sizes}
    return None


def align_single(source: list[str], output: list[str]) -> tuple[list[str], list[str]] | None:
    if len(source) != len(output):
        return None
    return source, output


def align_append(source: list[str], output: list[str]) -> tuple[list[str], list[str]] | None:
    originals: list[str] = []
    translations: list[str] = []
    output_index = 0

    for source_index, source_text in enumerate(source):
        if output_index >= len(output) or output[output_index] != source_text:
            return None
        originals.append(output[output_index])
        output_index += 1

        next_source = source[source_index + 1] if source_index + 1 < len(source) else None
        if output_index < len(output) and (next_source is None or output[output_index] != next_source):
            translations.append(output[output_index])
            output_index += 1
        else:
            # 与原文相同的段落会被写入脚本跳过，视为已保留。
            translations.append(source_text)

    if output_index != len(output):
        return None
    return originals, translations


def alignment(
    source: list[str] | None,
    output: list[str],
    layout: str,
) -> tuple[str, tuple[list[str], list[str]] | None]:
    if source is None:
        return "unpaired", None
    if layout == "replace":
        pairs = align_single(source, output)
        return ("replace", pairs) if pairs else ("misaligned", None)
    if layout == "append":
        pairs = align_append(source, output)
        return ("append", pairs) if pairs else ("misaligned", None)

    single = align_single(source, output)
    if single is not None:
        return "replace", single
    appended = align_append(source, output)
    if appended is not None:
        return "append", appended
    return "misaligned", None


def kept_language_changed(source_text: str, output_text: str, language: str) -> bool:
    if not source_text or not output_text or source_text == output_text:
        return False
    if language == "vi":
        return bool(VIET.search(source_text) and not HAN.search(source_text) and not KANA.search(source_text))
    if language == "en":
        return bool(LATIN.search(source_text) and not VIET.search(source_text) and not HAN.search(source_text) and not KANA.search(source_text))
    if language == "zh":
        return bool(HAN.search(source_text) and not KANA.search(source_text))
    return False


def check(
    source: list[str] | None,
    output: list[str],
    keep_language: str,
    layout: str = "auto",
    source_shape: dict | None = None,
    output_shape: dict | None = None,
) -> dict:
    issues = []

    def add(code, level, message, items=None):
        issues.append({"code": code, "level": level, "message": message, "items": items or []})

    c1 = [i for i, text in enumerate(output) if RTF.search(text)]
    if c1:
        add("C1", "error", "正文出现 RTF/控制符残留", [{"index": i, "text": output[i][:80]} for i in c1[:10]])

    c2 = [i for i, text in enumerate(output) if SOURCE_MARKS.search(text)]
    if c2:
        add("C2", "error", "正文出现外部来源痕迹", [{"index": i, "text": output[i][:80]} for i in c2[:10]])

    c3 = [i for i, text in enumerate(output) if FONT_NAMES.search(text)]
    if c3:
        add("C3", "error", "正文出现字体名", [{"index": i, "text": output[i][:80]} for i in c3[:10]])

    c9 = [i for i, text in enumerate(output) if TOKEN_ARTIFACTS.search(text)]
    if c9:
        add("C9", "error", "正文出现 tokenizer 伪影", [{"index": i, "text": output[i][:80]} for i in c9[:10]])

    c10 = [i for i, text in enumerate(output) if PLACEHOLDERS.search(text)]
    if c10:
        add("C10", "error", "正文出现占位符", [{"index": i, "text": output[i][:80]} for i in c10[:10]])

    c4 = [i for i in range(1, len(output)) if output[i] and output[i] == output[i - 1]]
    if c4:
        add("C4", "error", "连续重复段落", [{"index": i, "text": output[i][:60]} for i in c4[:10]])

    counts = Counter()
    source_counts = Counter()
    if source is not None:
        for text in source:
            for sentence in SENTENCE_SPLIT.split(text):
                sentence = sentence.strip()
                if len(sentence) >= 12:
                    source_counts[sentence] += 1
    for text in output:
        for sentence in SENTENCE_SPLIT.split(text):
            sentence = sentence.strip()
            if len(sentence) < 12 or re.fullmatch(r"[_\W]+", sentence):
                continue
            if not re.search(r"[a-z\u4e00-\u9fff]", sentence):
                continue
            counts[sentence] += 1
    repeated = [
        (sentence, count - source_counts.get(sentence, 0))
        for sentence, count in counts.items()
        if count - source_counts.get(sentence, 0) > 2
    ]
    if repeated:
        level = "error" if any(count > 5 for _, count in repeated) else "warning"
        add("C5", level, "同一句子重复出现", [{"count": count, "text": sentence[:60]} for sentence, count in sorted(repeated, key=lambda item: -item[1])[:10]])

    active_layout, pairs = alignment(source, output, layout)
    if active_layout == "misaligned":
        add("C0", "error", "源文与输出段落结构无法对齐")

    original_texts: list[str] | None = None
    translation_texts: list[str] | None = None
    if pairs:
        original_texts, translation_texts = pairs

    if source is not None and original_texts and translation_texts:
        def norm(tokens):
            out = []
            for token in tokens:
                token = token.rstrip(".,").replace(",", "")
                if token:
                    out.append(token)
            return out

        source_digits = Counter(norm([digit for text in source for digit in DIGITS.findall(text)]))
        output_digits = Counter(norm([digit for text in translation_texts for digit in DIGITS.findall(text)]))
        diff = (source_digits - output_digits) + (output_digits - source_digits)
        if diff:
            add(
                "C6",
                "error",
                "数字 token 与源文件不一致",
                [
                    {"token": token, "source": source_digits.get(token, 0), "output": output_digits.get(token, 0)}
                    for token in list(diff)[:10]
                ],
            )

    if source is not None and translation_texts and keep_language != "none":
        compared_outputs = translation_texts if active_layout == "replace" else original_texts
        changed = [
            {"index": i, "source": source_text[:60], "output": output_text[:60]}
            for i, (source_text, output_text) in enumerate(zip(source, compared_outputs or []))
            if kept_language_changed(source_text, output_text, keep_language)
        ]
        if changed:
            add("C7", "error", f"{keep_language} 段落被改动", changed[:10])

    if source is not None and translation_texts:
        missing = [
            {"index": i, "source": source[i][:60]}
            for i, (source_text, translated) in enumerate(zip(source, translation_texts))
            if source_text and not translated
        ]
        if missing:
            add("C8", "warning", "源文有内容但输出为空", missing[:10])

    if source_shape and output_shape:
        size_changed = source_shape.get("sizes") != output_shape.get("sizes")
        page_changed = (
            source_shape.get("pages") is not None
            and output_shape.get("pages") is not None
            and source_shape["pages"] != output_shape["pages"]
        )
        if size_changed or page_changed:
            add(
                "C9",
                "error",
                "页面尺寸或页数发生变化",
                [{"source": source_shape, "output": output_shape}],
            )

    errors = [issue for issue in issues if issue["level"] == "error"]
    return {
        "status": "fail" if errors else ("warn" if issues else "pass"),
        "paragraphs": len(output),
        "layout": active_layout,
        "issues": issues,
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="检查译文输出的结构、内容与页面风险")
    ap.add_argument("--source", help="源文件（docx/pdf/txt）")
    ap.add_argument("--output", required=True, help="输出文件（docx/pdf/txt）")
    ap.add_argument("--keep-language", default="vi", choices=["vi", "en", "zh", "none"])
    ap.add_argument("--layout", default="auto", choices=["auto", "replace", "append"])
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)

    try:
        output_path = Path(args.output)
        source_path = Path(args.source) if args.source else None
        output = load(output_path)
        source = load(source_path) if source_path else None
        source_shape = document_shape(source_path) if source_path else None
        output_shape = document_shape(output_path)
    except Exception as exc:  # noqa: BLE001
        print(f"无法读取文件：{exc}", file=sys.stderr)
        return 2

    result = check(source, output, args.keep_language, args.layout, source_shape, output_shape)

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(f"状态: {result['status']}  段落: {result['paragraphs']}  结构: {result['layout']}")
        for issue in result["issues"]:
            print(f"  [{issue['code']}/{issue['level']}] {issue['message']}")
            for item in issue["items"][:3]:
                print(f"      {item}")

    return 0 if result["status"] == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
