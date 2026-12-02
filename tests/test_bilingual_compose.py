"""compose_bilingual.py 的回归测试。

运行（在 document-layout-translator 目录下）：
    python -m unittest discover -s tests -p "test_bilingual*.py"

测试用 PIL 现场生成纯色小图，并用 pypdf 读取输出页面尺寸。
字体不随仓库分发：优先用 DLT_CJK_FONT 指向的字体，否则从系统常见 CJK 字体里挑一个；
都没有时，需要字体的用例跳过。
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image
from pypdf import PdfReader

SKILL_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = SKILL_ROOT / "scripts" / "compose_bilingual.py"
FONT_ENV_BODY = "DLT_CJK_FONT"
FONT_ENV_HEAD = "DLT_CJK_FONT_HEAD"


def find_cjk_font():
    env = os.environ.get(FONT_ENV_BODY, "").strip()
    if env and Path(env).is_file():
        return Path(env)
    candidates = [
        "C:/Windows/Fonts/simsun.ttc",
        "C:/Windows/Fonts/msyh.ttc",
        "C:/Windows/Fonts/simhei.ttf",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
        "/System/Library/Fonts/PingFang.ttc",
        "/System/Library/Fonts/STHeiti Light.ttc",
    ]
    for candidate in candidates:
        if Path(candidate).is_file():
            return Path(candidate)
    return None


class BilingualComposeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.font = find_cjk_font()

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="dlt-bilingual-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)

    # -- fixtures ---------------------------------------------------------
    def require_font(self):
        if self.font is None:
            self.skipTest(f"未找到可用的 CJK 字体（可用 {FONT_ENV_BODY} 指定）")

    def make_page(self, name, size, text_lines):
        image_path = self.tmp / f"{name}.png"
        Image.new("RGB", size, (255, 255, 255)).save(image_path)
        text_path = self.tmp / f"{name}.txt"
        text_path.write_text("\n".join(text_lines), encoding="utf-8")
        return {"image": str(image_path), "text": str(text_path)}

    def write_spec(self, pages, footer="Test footer"):
        spec_path = self.tmp / "spec.json"
        spec_path.write_text(
            json.dumps({"footer": footer, "pages": pages}, ensure_ascii=False),
            encoding="utf-8",
        )
        return spec_path

    def run_cli(self, spec_path, *extra_args, env_overrides=None):
        env = os.environ.copy()
        env.pop(FONT_ENV_BODY, None)
        env.pop(FONT_ENV_HEAD, None)
        env["PYTHONIOENCODING"] = "utf-8"
        if env_overrides:
            env.update(env_overrides)
        out_path = self.tmp / "out.pdf"
        proc = subprocess.run(
            [
                sys.executable,
                str(SCRIPT),
                "--spec",
                str(spec_path),
                "--out",
                str(out_path),
                *extra_args,
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
            timeout=180,
        )
        return proc, out_path

    def page_sizes(self, pdf_path):
        self.assertTrue(pdf_path.is_file(), "输出 PDF 不存在")
        reader = PdfReader(str(pdf_path))
        return [
            (float(page.mediabox.width), float(page.mediabox.height))
            for page in reader.pages
        ]

    def font_args(self):
        self.require_font()
        return ["--font-body", str(self.font), "--font-head", str(self.font)]

    # -- tests ------------------------------------------------------------
    def test_auto_landscape_image_uses_side_page(self):
        pages = [self.make_page("landscape", (1600, 1000), ["这是一行译文。"])]
        proc, out = self.run_cli(self.write_spec(pages), "--mode", "auto", *self.font_args())
        self.assertEqual(proc.returncode, 0, proc.stderr)
        sizes = self.page_sizes(out)
        self.assertEqual(len(sizes), 1)
        width, height = sizes[0]
        self.assertGreater(width, height, "横版图 + auto 应输出横版页面（宽 > 高）")

    def test_auto_portrait_image_uses_stack_page(self):
        pages = [self.make_page("portrait", (1000, 1600), ["这是一行译文。"])]
        proc, out = self.run_cli(self.write_spec(pages), "--mode", "auto", *self.font_args())
        self.assertEqual(proc.returncode, 0, proc.stderr)
        sizes = self.page_sizes(out)
        self.assertEqual(len(sizes), 1)
        width, height = sizes[0]
        self.assertGreater(height, width, "竖版图 + auto 应输出竖版页面（高 > 宽）")

    def test_auto_mixes_orientation_per_page(self):
        pages = [
            self.make_page("wide", (1600, 1000), ["第一页译文。"]),
            self.make_page("tall", (1000, 1600), ["第二页译文。"]),
        ]
        proc, out = self.run_cli(self.write_spec(pages), "--mode", "auto", *self.font_args())
        self.assertEqual(proc.returncode, 0, proc.stderr)
        sizes = self.page_sizes(out)
        self.assertEqual(len(sizes), 2, "两页短文本不应拆页")
        self.assertGreater(sizes[0][0], sizes[0][1], "第一页应跟随横版图")
        self.assertGreater(sizes[1][1], sizes[1][0], "第二页应跟随竖版图")

    def test_explicit_side_overrides_portrait_image(self):
        pages = [self.make_page("portrait", (1000, 1600), ["这是一行译文。"])]
        proc, out = self.run_cli(self.write_spec(pages), "--mode", "side", *self.font_args())
        self.assertEqual(proc.returncode, 0, proc.stderr)
        sizes = self.page_sizes(out)
        self.assertEqual(len(sizes), 1)
        width, height = sizes[0]
        self.assertGreater(width, height, "显式 --mode side 时竖版图也应输出横版页面")

    def test_long_text_splits_into_multiple_pages(self):
        long_lines = [f"第 {i} 行：这是一段用于验证拆页逻辑的较长中文译文内容。" for i in range(1, 301)]
        pages = [self.make_page("long", (1000, 1600), long_lines)]
        proc, out = self.run_cli(self.write_spec(pages), "--mode", "auto", *self.font_args())
        self.assertEqual(proc.returncode, 0, proc.stderr)
        sizes = self.page_sizes(out)
        self.assertGreater(len(sizes), 1, "300 行文本应触发拆页（输出页数 > 1）")

    def test_font_from_environment_is_used(self):
        self.require_font()
        pages = [self.make_page("portrait", (1000, 1600), ["这是一行译文。"])]
        proc, out = self.run_cli(
            self.write_spec(pages),
            "--mode",
            "auto",
            env_overrides={FONT_ENV_BODY: str(self.font), FONT_ENV_HEAD: str(self.font)},
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(len(self.page_sizes(out)), 1)

    def test_missing_font_exits_nonzero(self):
        pages = [self.make_page("landscape", (1600, 1000), ["text"])]
        proc, out = self.run_cli(self.write_spec(pages), "--mode", "auto")
        self.assertNotEqual(proc.returncode, 0, "未给字体且无环境变量时应以非零退出")
        self.assertFalse(out.exists(), "字体缺失时不应写出 PDF")
        combined = proc.stdout + proc.stderr
        self.assertIn("--font-body", combined)
        self.assertIn(FONT_ENV_BODY, combined)


if __name__ == "__main__":
    unittest.main()
