"""两个渲染器对「空 text + mask=true」的拒绝逻辑测试。"""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image
from reportlab.pdfgen import canvas

PACKAGE_DIR = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = PACKAGE_DIR / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

import render_pdf_overlay  # noqa: E402
import render_raster_overlay  # noqa: E402

def _resolve_cjk_font() -> Path:
    """优先 DLT_CJK_FONT，其次各平台常见 CJK 字体；都没有则返回首个候选用于 skip 提示。"""
    env = os.environ.get("DLT_CJK_FONT")
    candidates = [env] if env else []
    candidates += [
        r"C:\Windows\Fonts\simsun.ttc",
        r"C:\Windows\Fonts\msyh.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJKsc-Regular.otf",
        "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
        "/System/Library/Fonts/PingFang.ttc",
    ]
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return Path(candidate)
    return Path(candidates[0] or candidates[1])


CJK_FONT = _resolve_cjk_font()
FONT_AVAILABLE = CJK_FONT.is_file()


def make_one_page_pdf(path: Path) -> None:
    pdf = canvas.Canvas(str(path), pagesize=(595, 842))
    pdf.setFont("Helvetica", 12)
    pdf.drawString(72, 760, "Hello")
    pdf.showPage()
    pdf.save()


@unittest.skipUnless(FONT_AVAILABLE, f"CJK font not available: {CJK_FONT}")
class RenderOverlayGuardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._temp = tempfile.TemporaryDirectory(prefix="dlt-render-test-")
        cls.temp_dir = Path(cls._temp.name)
        cls.pdf = cls.temp_dir / "source.pdf"
        make_one_page_pdf(cls.pdf)
        cls.page_png = cls.temp_dir / "page.png"
        Image.new("RGB", (200, 300), "white").save(cls.page_png)

    @classmethod
    def tearDownClass(cls):
        cls._temp.cleanup()

    def pdf_manifest_data(self, text: str, mask: bool) -> dict:
        return {
            "version": 1,
            "dpi": 120,
            "fonts": {"body": {"path": str(CJK_FONT), "index": 0}},
            "pages": [
                {
                    "index": 0,
                    "replacements": [
                        {
                            "box": [72, 700, 300, 730],
                            "source": "Hello",
                            "text": text,
                            "font": "body",
                            "size": 11,
                            "mask": mask,
                        }
                    ],
                }
            ],
        }

    def raster_manifest_data(self, text: str, mask: bool) -> dict:
        return {
            "version": 1,
            "page_size_points": [595, 842],
            "fonts": {"body": {"path": str(CJK_FONT), "index": 0}},
            "pages": [
                {
                    "image": self.page_png.name,
                    "coordinate_width": 200,
                    "coordinate_height": 300,
                    "replacements": [
                        {
                            "box": [20, 20, 120, 50],
                            "source": "Hello",
                            "text": text,
                            "font": "body",
                            "size_px": 18,
                            "mask": mask,
                        }
                    ],
                }
            ],
        }

    def test_pdf_parser_rejects_empty_text_with_mask(self):
        with self.assertRaises(ValueError) as context:
            render_pdf_overlay.parse_manifest(self.pdf_manifest_data("   ", True), 1)
        message = str(context.exception)
        self.assertIn("Page 1", message)
        self.assertIn("mask=true", message)
        self.assertIn("empty text", message)
        self.assertIn("box=", message)
        self.assertIn("72", message)

    def test_pdf_parser_allows_empty_text_without_mask(self):
        _, data, replacements = render_pdf_overlay.parse_manifest(
            self.pdf_manifest_data("", False), 1
        )
        self.assertEqual(len(replacements), 1)
        self.assertEqual(replacements[0].text, "")
        self.assertFalse(replacements[0].mask)

    def test_raster_parser_rejects_empty_text_with_mask(self):
        with self.assertRaises(ValueError) as context:
            render_raster_overlay.parse_manifest(
                self.raster_manifest_data(" \n ", True), self.temp_dir
            )
        message = str(context.exception)
        self.assertIn("Page 1", message)
        self.assertIn("mask=true", message)
        self.assertIn("empty text", message)
        self.assertIn("box=", message)
        self.assertIn("20", message)

    def test_raster_parser_allows_empty_text_without_mask(self):
        pages, _ = render_raster_overlay.parse_manifest(
            self.raster_manifest_data("", False), self.temp_dir
        )
        self.assertEqual(len(pages[0]["replacements"]), 1)
        self.assertEqual(pages[0]["replacements"][0].text, "")
        self.assertFalse(pages[0]["replacements"][0].mask)

    def test_font_override_replaces_manifest_path(self):
        data = self.pdf_manifest_data("Hello", True)
        data["fonts"]["body"]["path"] = str(self.temp_dir / "missing-font.ttf")
        render_pdf_overlay.parse_manifest(data, 1, font_override=CJK_FONT)
        self.assertEqual(data["fonts"]["body"]["path"], str(CJK_FONT))

    def test_pdf_command_rejects_empty_text_with_mask(self):
        manifest_path = self.temp_dir / "bad-pdf-manifest.json"
        manifest_path.write_text(
            json.dumps(self.pdf_manifest_data("", True), ensure_ascii=False),
            encoding="utf-8",
        )
        output = self.temp_dir / "bad-pdf-output.pdf"
        result = subprocess.run(
            [
                sys.executable,
                str(SCRIPTS_DIR / "render_pdf_overlay.py"),
                "--source",
                str(self.pdf),
                "--manifest",
                str(manifest_path),
                "--output",
                str(output),
            ],
            cwd=str(PACKAGE_DIR),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("empty text", result.stderr)
        self.assertFalse(output.exists())

    def test_raster_command_rejects_empty_text_with_mask(self):
        manifest_path = self.temp_dir / "bad-raster-manifest.json"
        manifest_path.write_text(
            json.dumps(self.raster_manifest_data("", True), ensure_ascii=False),
            encoding="utf-8",
        )
        output = self.temp_dir / "bad-raster-output.pdf"
        result = subprocess.run(
            [
                sys.executable,
                str(SCRIPTS_DIR / "render_raster_overlay.py"),
                "--manifest",
                str(manifest_path),
                "--output",
                str(output),
            ],
            cwd=str(PACKAGE_DIR),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("empty text", result.stderr)
        self.assertFalse(output.exists())

    def test_pdf_command_still_renders_non_empty_text(self):
        manifest_path = self.temp_dir / "good-pdf-manifest.json"
        manifest_path.write_text(
            json.dumps(self.pdf_manifest_data("Hello", True), ensure_ascii=False),
            encoding="utf-8",
        )
        output = self.temp_dir / "good-pdf-output.pdf"
        result = subprocess.run(
            [
                sys.executable,
                str(SCRIPTS_DIR / "render_pdf_overlay.py"),
                "--source",
                str(self.pdf),
                "--manifest",
                str(manifest_path),
                "--output",
                str(output),
            ],
            cwd=str(PACKAGE_DIR),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(output.is_file())
        self.assertGreater(output.stat().st_size, 0)


if __name__ == "__main__":
    unittest.main()
