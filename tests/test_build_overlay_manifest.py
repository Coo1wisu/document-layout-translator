"""build_overlay_manifest.py 的回归测试（标准库 unittest，无外部 PDF 依赖）。"""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from reportlab.pdfgen import canvas

PACKAGE_DIR = Path(__file__).resolve().parents[1]
SCRIPT = PACKAGE_DIR / "scripts" / "build_overlay_manifest.py"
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


def make_two_page_pdf(path: Path) -> None:
    pdf = canvas.Canvas(str(path), pagesize=(595, 842))
    pdf.setFont("Helvetica", 12)
    pdf.drawString(72, 760, "Hello")
    pdf.drawString(72, 740, "World")
    pdf.showPage()
    pdf.setFont("Helvetica", 12)
    pdf.drawString(72, 760, "Goodbye")
    pdf.showPage()
    pdf.save()


@unittest.skipUnless(FONT_AVAILABLE, f"CJK font not available: {CJK_FONT}")
class BuildOverlayManifestTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._temp = tempfile.TemporaryDirectory(prefix="dlt-build-test-")
        cls.temp_dir = Path(cls._temp.name)
        cls.pdf = cls.temp_dir / "sample.pdf"
        make_two_page_pdf(cls.pdf)

    @classmethod
    def tearDownClass(cls):
        cls._temp.cleanup()

    def run_build(self, out: Path, *extra: str, with_font: bool = True, env_extra=None):
        command = [sys.executable, str(SCRIPT), "--pdf", str(self.pdf), "--out", str(out)]
        if with_font:
            command += ["--font", str(CJK_FONT)]
        command += list(extra)
        env = os.environ.copy()
        env.pop("DLT_CJK_FONT", None)
        if env_extra:
            env.update(env_extra)
        return subprocess.run(
            command,
            cwd=str(PACKAGE_DIR),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
        )

    def read_manifest(self, path: Path) -> dict:
        return json.loads(path.read_text(encoding="utf-8"))

    def all_replacements(self, manifest: dict) -> list[dict]:
        return [item for page in manifest["pages"] for item in page["replacements"]]

    def test_missing_terms_keeps_empty_text_and_marks_incomplete(self):
        out = self.temp_dir / "no-terms.json"
        result = self.run_build(out)

        self.assertEqual(result.returncode, 1, result.stderr)
        manifest = self.read_manifest(out)
        self.assertEqual(manifest["status"], "incomplete")
        self.assertGreater(manifest["untranslated"], 0)
        self.assertEqual(len(manifest["untranslated_ids"]), manifest["untranslated"])

        replacements = self.all_replacements(manifest)
        self.assertTrue(replacements)
        self.assertTrue(all(item["text"] == "" for item in replacements))
        self.assertTrue(all(item["source"] for item in replacements))

        manifest_ids = {item["id"] for item in replacements}
        self.assertTrue(set(manifest["untranslated_ids"]) <= manifest_ids)
        self.assertEqual(set(manifest["untranslated_ids"]), manifest_ids)

        summary = json.loads(result.stdout.strip())
        self.assertEqual(summary["status"], "incomplete")
        self.assertEqual(summary["untranslated"], manifest["untranslated"])

    def test_complete_terms_exit_zero_and_status_ok(self):
        draft_path = self.temp_dir / "draft.json"
        draft_result = self.run_build(draft_path, "--allow-incomplete")
        self.assertEqual(draft_result.returncode, 0, draft_result.stderr)

        draft = self.read_manifest(draft_path)
        terms = {}
        for item in self.all_replacements(draft):
            terms[item["source"]] = f"译文{len(terms) + 1}"
        terms_path = self.temp_dir / "terms.json"
        terms_path.write_text(json.dumps(terms, ensure_ascii=False), encoding="utf-8")

        out = self.temp_dir / "complete.json"
        result = self.run_build(out, "--terms", str(terms_path))

        self.assertEqual(result.returncode, 0, result.stderr)
        manifest = self.read_manifest(out)
        self.assertEqual(manifest["status"], "ok")
        self.assertEqual(manifest["untranslated"], 0)
        self.assertEqual(manifest["untranslated_ids"], [])
        self.assertTrue(all(item["text"] for item in self.all_replacements(manifest)))

    def test_allow_incomplete_keeps_empty_text_and_exits_zero(self):
        out = self.temp_dir / "allowed-incomplete.json"
        result = self.run_build(out, "--allow-incomplete")

        self.assertEqual(result.returncode, 0, result.stderr)
        manifest = self.read_manifest(out)
        self.assertEqual(manifest["status"], "incomplete")
        self.assertGreater(manifest["untranslated"], 0)
        self.assertTrue(all(item["text"] == "" for item in self.all_replacements(manifest)))

    def test_existing_output_requires_overwrite(self):
        out = self.temp_dir / "existing.json"
        first = self.run_build(out, "--allow-incomplete")
        self.assertEqual(first.returncode, 0, first.stderr)
        before = out.read_bytes()
        self.assertEqual(list(out.parent.glob(f".{out.name}.*.tmp")), [])

        refused = self.run_build(out, "--allow-incomplete")
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("already exists", refused.stderr)
        self.assertIn("--overwrite", refused.stderr)
        self.assertEqual(out.read_bytes(), before)

        replaced = self.run_build(out, "--allow-incomplete", "--overwrite")
        self.assertEqual(replaced.returncode, 0, replaced.stderr)
        self.assertEqual(self.read_manifest(out)["status"], "incomplete")
        self.assertEqual(list(out.parent.glob(f".{out.name}.*.tmp")), [])

    def test_font_requires_flag_or_environment(self):
        out = self.temp_dir / "no-font.json"
        result = self.run_build(out, with_font=False)

        self.assertEqual(result.returncode, 2)
        self.assertIn("DLT_CJK_FONT", result.stderr)
        self.assertIn("--font", result.stderr)
        self.assertFalse(out.exists())

        env_out = self.temp_dir / "env-font.json"
        env_result = self.run_build(
            env_out,
            "--allow-incomplete",
            with_font=False,
            env_extra={"DLT_CJK_FONT": str(CJK_FONT)},
        )
        self.assertEqual(env_result.returncode, 0, env_result.stderr)
        manifest = self.read_manifest(env_out)
        self.assertTrue(Path(manifest["fonts"]["body"]["path"]).is_file())


if __name__ == "__main__":
    unittest.main()
