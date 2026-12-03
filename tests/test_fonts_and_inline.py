"""字体检测和推荐选择测试。"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import detect_fonts  # noqa: E402


class DetectFontsTest(unittest.TestCase):
    def test_platform_candidates_include_platform_specific_fonts(self):
        with patch.object(detect_fonts.platform, "system", return_value="Darwin"):
            darwin = " ".join(str(path) for path in detect_fonts.candidates())
        self.assertIn("PingFang", darwin)

        font_dirs = [
            Path(r"C:\Windows\Fonts"),
            Path(r"D:\AgentFonts"),
        ]
        with patch.object(detect_fonts.platform, "system", return_value="Windows"), patch.object(
            detect_fonts, "_windows_font_dirs", return_value=font_dirs
        ):
            windows = " ".join(str(path) for path in detect_fonts.candidates())
        self.assertIn("YuGothR.ttc", windows)
        self.assertIn(r"D:\AgentFonts", windows)

        with patch.object(detect_fonts.platform, "system", return_value="Linux"):
            linux = " ".join(str(path) for path in detect_fonts.candidates())
        self.assertIn("NotoSansCJK", linux)

    def test_recommendation_skips_first_font_when_it_is_missing_glyphs(self):
        fonts = [
            {"path": "first.ttf", "coverage": "missing", "family": "First"},
            {"path": "second.ttf", "coverage": "full", "family": "Second"},
        ]
        with patch.object(detect_fonts, "available_fonts", return_value=fonts), patch.object(
            detect_fonts, "_has_fonttools", return_value=True
        ):
            chosen = detect_fonts.recommend_for_text("需要覆盖")
        self.assertEqual(chosen["path"], "second.ttf")

    def test_recommendation_returns_none_when_no_font_covers_text(self):
        fonts = [{"path": "first.ttf", "coverage": "missing", "family": "First"}]
        with patch.object(detect_fonts, "available_fonts", return_value=fonts), patch.object(
            detect_fonts, "_has_fonttools", return_value=True
        ):
            self.assertIsNone(detect_fonts.recommend_for_text("缺失"))

    def test_main_fails_when_no_font_covers_requested_text(self):
        fonts = [{"path": "first.ttf", "coverage": "missing", "family": "First", "missing_chars": "字"}]
        with patch.object(detect_fonts, "available_fonts", return_value=fonts), patch.object(
            detect_fonts, "_has_fonttools", return_value=True
        ), patch("builtins.print"):
            self.assertEqual(detect_fonts.main(["--text", "字"]), 1)

    def test_fonttools_unavailable_degrades_to_unknown(self):
        with patch.object(detect_fonts, "_has_fonttools", return_value=False):
            info = detect_fonts.inspect_font(Path("unused.ttf"), "文本")
        self.assertEqual(info["coverage"], "unknown")


if __name__ == "__main__":
    unittest.main()
