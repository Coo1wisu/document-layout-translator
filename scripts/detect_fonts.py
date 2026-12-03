#!/usr/bin/env python3
"""跨平台字体检测：列出候选字体并检查目标文本的字形覆盖。

用法：
    python scripts/detect_fonts.py
    python scripts/detect_fonts.py --text "合同专用条件"
    python scripts/detect_fonts.py --text "مرحبا" --json

没有 fontTools 时会退化为“仅检查文件存在”，并明确标记覆盖未知。
"""

from __future__ import annotations

import argparse
import json
import os
import platform
from pathlib import Path


def _windows_font_dirs() -> list[Path]:
    roots = []
    if os.environ.get("WINDIR"):
        roots.append(Path(os.environ["WINDIR"]) / "Fonts")
    elif os.environ.get("SystemRoot"):
        roots.append(Path(os.environ["SystemRoot"]) / "Fonts")
    else:
        roots.append(Path(r"C:\Windows\Fonts"))
    if os.environ.get("LOCALAPPDATA"):
        roots.append(Path(os.environ["LOCALAPPDATA"]) / "Microsoft" / "Windows" / "Fonts")
    return roots


def _candidate_paths() -> list[Path]:
    system = platform.system()
    paths: list[Path] = []

    if system == "Darwin":
        paths.extend(
            Path(item)
            for item in [
                "/System/Library/Fonts/PingFang.ttc",
                "/System/Library/Fonts/Supplemental/Songti.ttc",
                "/System/Library/Fonts/STHeiti Medium.ttc",
                "/System/Library/Fonts/Hiragino Sans GB.ttc",
                "/System/Library/Fonts/ヒラギノ角ゴシック W3.ttc",
                "/Library/Fonts/Arial Unicode.ttf",
                "/System/Library/Fonts/Supplemental/Arial.ttf",
                "/System/Library/Fonts/Helvetica.ttc",
                str(Path.home() / "Library/Fonts/Songti.ttc"),
                str(Path.home() / "Library/Fonts/Arial Unicode.ttf"),
            ]
        )
    elif system == "Windows":
        names = [
            "simsun.ttc",
            "msyh.ttc",
            "simhei.ttf",
            "Deng.ttf",
            "YuGothR.ttc",
            "YuGothM.ttc",
            "meiryo.ttc",
            "arialuni.ttf",
            "arial.ttf",
            "segoeui.ttf",
            "tahoma.ttf",
            "times.ttf",
        ]
        for root in _windows_font_dirs():
            paths.extend(root / name for name in names)
    else:
        paths.extend(
            Path(item)
            for item in [
                "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
                "/usr/share/fonts/opentype/noto/NotoSerifCJK-Regular.ttc",
                "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
                "/usr/share/fonts/truetype/noto/NotoSansArabic-Regular.ttf",
                "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
                "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
                "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
                "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
                "/usr/share/fonts/truetype/arphic/uming.ttc",
                str(Path.home() / ".fonts/NotoSansCJK-Regular.ttc"),
                str(Path.home() / ".local/share/fonts/NotoSansCJK-Regular.ttc"),
            ]
        )

    seen: set[Path] = set()
    unique: list[Path] = []
    for path in paths:
        if path in seen:
            continue
        seen.add(path)
        unique.append(path)
    return unique


def candidates() -> list[Path]:
    return _candidate_paths()


def _has_fonttools() -> bool:
    try:
        import fontTools  # noqa: F401

        return True
    except ImportError:
        return False


def _font_faces(font_path: Path):
    from fontTools.ttLib import TTCollection, TTFont

    if font_path.suffix.lower() in {".ttc", ".otc"}:
        collection = TTCollection(str(font_path), lazy=True)
        return collection.fonts
    return [TTFont(str(font_path), lazy=True)]


def _family_name(font) -> str:
    try:
        return str(font["name"].getDebugName(1) or "").strip()
    except Exception:
        return ""


def inspect_font(font_path: Path, text: str) -> dict:
    """检查一个字体文件；TTC/OTC 会在所有子字体中寻找最佳覆盖。"""
    if not _has_fonttools():
        return {"coverage": "unknown", "missing_chars": "", "family": ""}

    try:
        best_missing: list[str] | None = None
        best_family = ""
        for font in _font_faces(font_path):
            family = _family_name(font)
            cmap = font.getBestCmap() or {}
            missing = sorted({ch for ch in text if ch.strip() and ord(ch) not in cmap})
            if not missing:
                return {"coverage": "full", "missing_chars": "", "family": family}
            if best_missing is None or len(missing) < len(best_missing):
                best_missing = missing
                best_family = family
        return {
            "coverage": "missing",
            "missing_chars": "".join(best_missing or []),
            "family": best_family,
        }
    except Exception:
        return {"coverage": "unknown", "missing_chars": "", "family": ""}


def available_fonts(text: str = "") -> list[dict]:
    result = []
    for path in _candidate_paths():
        if not path.is_file():
            continue
        info = inspect_font(path, text) if text else {"coverage": "unknown", "missing_chars": "", "family": ""}
        result.append({"path": str(path), **info})
    return result


def recommend_for_text(text: str) -> dict | None:
    """优先返回覆盖完整的字体；fontTools 不可用时返回首个存在字体。"""
    fonts = available_fonts(text)
    for item in fonts:
        if item["coverage"] == "full":
            return item
    if not _has_fonttools():
        return fonts[0] if fonts else None
    return None


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="列出跨平台可用字体并检查字形覆盖")
    ap.add_argument("--text", default="", help="需要覆盖的字符样本")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)

    available = available_fonts(args.text)
    recommended = None
    if available:
        if args.text:
            recommended = next((item for item in available if item["coverage"] == "full"), None)
            if recommended is None and not _has_fonttools():
                recommended = available[0]
        else:
            recommended = available[0]

    result = {
        "platform": platform.system(),
        "available": available,
        "recommended": recommended["path"] if recommended else None,
        "recommended_family": recommended["family"] if recommended else "",
        "checked_text": args.text,
        "fonttools": "yes" if _has_fonttools() else "no",
    }

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(f"平台: {result['platform']}   fontTools: {result['fonttools']}")
        if not available:
            print("没有找到候选字体。请安装字体，或用 --font 指定 Word 字体名。")
        for item in available:
            note = {
                "full": "覆盖完整",
                "missing": f"缺字: {item['missing_chars']}",
                "unknown": "未验证覆盖",
            }[item["coverage"]]
            family = f"  字体族: {item['family']}" if item["family"] else ""
            print(f"  {item['path']}  ({note}){family}")
        if recommended:
            family = f" / {recommended['family']}" if recommended["family"] else ""
            print(f"推荐: {recommended['path']}{family}")
        elif args.text:
            print("没有字体完整覆盖指定文本。")

    if not available:
        return 1
    if args.text and recommended is None:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
