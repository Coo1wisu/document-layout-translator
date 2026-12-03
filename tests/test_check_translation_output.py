"""交付前体检脚本的单元测试（合成 DOCX，不依赖外部文件）。"""

import sys
import tempfile
import unittest
from pathlib import Path

from docx import Document

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import check_translation_output as checker  # noqa: E402


def make_docx(path: Path, paragraphs):
    doc = Document()
    for text in paragraphs:
        doc.add_paragraph(text)
    doc.save(str(path))


class CheckerTest(unittest.TestCase):
    def run_check(self, output_paras, source_paras=None, keep="vi"):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out.docx"
            make_docx(out, output_paras)
            src = None
            if source_paras is not None:
                src = Path(tmp) / "src.docx"
                make_docx(src, source_paras)
            return checker.check(
                checker.load(src) if src else None,
                checker.load(out),
                keep,
            )

    def codes(self, result):
        return {i["code"] for i in result["issues"]}

    def test_clean_output_passes(self):
        result = self.run_check(["这是正常的中文译文。", "第二段也是中文。"])
        self.assertEqual(result["status"], "pass")

    def test_rtf_residue(self):
        result = self.run_check([r"\fs22\bord1\shad0 残留文本"])
        self.assertIn("C1", self.codes(result))

    def test_bare_rtf_control_word(self):
        result = self.run_check([r"\b 加粗残留"])
        self.assertIn("C1", self.codes(result))

    def test_external_source_marks(self):
        result = self.run_check(["原始内容存档于 2019-09-21。", "维基文库中相关的原始文献"])
        self.assertIn("C2", self.codes(result))

    def test_font_name_in_body(self):
        result = self.run_check(["TNHH KH THH 黑体 乱码"])
        self.assertIn("C3", self.codes(result))

    def test_duplicate_paragraphs(self):
        text = "这一段的长度超过二十个字符，用来测试重复段落检测。"
        result = self.run_check([text, text])
        self.assertIn("C4", self.codes(result))

    def test_short_duplicate_paragraph(self):
        result = self.run_check(["重复", "重复"])
        self.assertIn("C4", self.codes(result))

    def test_repeated_sentence(self):
        sentence = "本合同项下的付款应按约定日期支付给分包商。"
        result = self.run_check([sentence] * 6)
        self.assertIn("C5", self.codes(result))

    def test_number_mismatch(self):
        result = self.run_check(["金额为 VND 100,000。"], ["Amount is VND 200,000."])
        self.assertIn("C6", self.codes(result))

    def test_kept_language_untouched(self):
        vi = "Điều 4. Ngày khởi công"
        result = self.run_check([vi], [vi], keep="vi")
        self.assertNotIn("C7", self.codes(result))

    def test_kept_language_changed(self):
        result = self.run_check(["第 4 条 开工日期"], ["Điều 4. Ngày khởi công"], keep="vi")
        self.assertIn("C7", self.codes(result))

    def test_kept_english_changed(self):
        result = self.run_check(["这是中文译文"], ["English source"], keep="en")
        self.assertIn("C7", self.codes(result))

    def test_kept_chinese_changed(self):
        result = self.run_check(["English output"], ["中文原文"], keep="zh")
        self.assertIn("C7", self.codes(result))

    def test_tokenizer_artifacts(self):
        result = self.run_check(["▁{CENNG TY", "正常中文"])
        self.assertIn("C9", self.codes(result))

    def test_placeholder_text(self):
        result = self.run_check(["金额为〔数字或编号请核对英文原文〕"])
        self.assertIn("C10", self.codes(result))

    def test_missing_translation_warns(self):
        result = self.run_check(["", "有译文"], ["English one", "English two"])
        self.assertIn("C8", self.codes(result))
        self.assertEqual(result["status"], "warn")

    def test_append_layout_does_not_double_count_original_text(self):
        source = ["English clause 100", "Điều 1. Giá trị 200"]
        output = [
            "English clause 100",
            "中文条款 100",
            "Điều 1. Giá trị 200",
            "越南第 1 条 200",
        ]
        result = checker.check(source, output, "vi", layout="append")
        self.assertEqual(result["layout"], "append")
        self.assertNotIn("C6", self.codes(result))
        self.assertNotIn("C7", self.codes(result))
        self.assertEqual(result["status"], "pass")

    def test_page_size_change_is_reported(self):
        source_shape = {"kind": "docx", "pages": None, "sizes": [(595.3, 841.9)]}
        output_shape = {"kind": "docx", "pages": None, "sizes": [(841.9, 595.3)]}
        result = checker.check(["中文"], ["中文"], "none", source_shape=source_shape, output_shape=output_shape)
        self.assertIn("C9", self.codes(result))


if __name__ == "__main__":
    unittest.main()
