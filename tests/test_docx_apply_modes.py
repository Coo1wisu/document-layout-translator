"""DOCX 替换/追加模式、安全边界和格式保留测试。"""

from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "docx_translate_apply.py"


def build_docx(path: Path, paragraphs):
    doc = Document()
    for text in paragraphs:
        doc.add_paragraph(text)
    doc.save(str(path))


def run(src, mapping, out, mode=None, font="source", overwrite=False, allow_partial=False):
    args = [
        sys.executable,
        str(SCRIPT),
        "--docx",
        str(src),
        "--map",
        str(mapping),
        "--out",
        str(out),
        "--font",
        font,
    ]
    if mode:
        args += ["--mode", mode]
    if overwrite:
        args.append("--overwrite")
    if allow_partial:
        args.append("--allow-partial-map")
    return subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace")


class AutoModeTest(unittest.TestCase):
    def test_monolingual_replaces(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            src = tmp / "in.docx"
            build_docx(src, ["English one", "English two"])
            mapping = tmp / "map.tsv"
            mapping.write_text("0\t中文一\n1\tEnglish two\n", encoding="utf-8")
            out = tmp / "out.docx"

            proc = run(src, mapping, out)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            texts = [p.text for p in Document(str(out)).paragraphs if p.text.strip()]
            self.assertEqual(texts, ["中文一", "English two"])

    def test_company_name_does_not_trigger_append(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            src = tmp / "in.docx"
            build_docx(src, ["本合同由承包方执行。", "ACME CO., LTD"])
            mapping = tmp / "map.tsv"
            mapping.write_text(
                "0\tThis contract is performed by the contractor.\n1\tACME CO., LTD\n",
                encoding="utf-8",
            )
            out = tmp / "out.docx"

            proc = run(src, mapping, out)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            texts = [p.text for p in Document(str(out)).paragraphs if p.text.strip()]
            self.assertEqual(
                texts,
                ["This contract is performed by the contractor.", "ACME CO., LTD"],
            )
            self.assertIn("mode=replace", proc.stdout)

    def test_multilingual_appends(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            src = tmp / "in.docx"
            build_docx(
                src,
                [
                    "English clause one is complete.",
                    "Điều một. Nội dung tiếng Việt đầy đủ.",
                    "English clause two is complete.",
                    "Điều hai. Nội dung tiếng Việt đầy đủ.",
                ],
            )
            mapping = tmp / "map.tsv"
            mapping.write_text(
                "0\t中文条款一。\n"
                "1\tĐiều một. Nội dung tiếng Việt đầy đủ.\n"
                "2\tEnglish clause two is complete.\n"
                "3\tĐiều hai. Nội dung tiếng Việt đầy đủ.\n",
                encoding="utf-8",
            )
            out = tmp / "out.docx"

            proc = run(src, mapping, out)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            texts = [p.text for p in Document(str(out)).paragraphs if p.text.strip()]
            self.assertEqual(texts[:2], ["English clause one is complete.", "中文条款一。"])
            self.assertIn("mode=append", proc.stdout)


class SafetyTest(unittest.TestCase):
    def test_refuses_source_as_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            src = tmp / "in.docx"
            build_docx(src, ["English one"])
            mapping = tmp / "map.tsv"
            mapping.write_text("0\t中文一\n", encoding="utf-8")
            proc = run(src, mapping, src, mode="replace")
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("不能与源文件相同", proc.stderr)

    def test_refuses_existing_output_without_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            src = tmp / "in.docx"
            out = tmp / "out.docx"
            build_docx(src, ["English one"])
            build_docx(out, ["existing"])
            mapping = tmp / "map.tsv"
            mapping.write_text("0\t中文一\n", encoding="utf-8")

            proc = run(src, mapping, out, mode="replace")
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("--overwrite", proc.stderr)

            proc = run(src, mapping, out, mode="replace", overwrite=True)
            self.assertEqual(proc.returncode, 0, proc.stderr)

    def test_rejects_invalid_and_duplicate_map_indexes(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            src = tmp / "in.docx"
            build_docx(src, ["English one"])
            out = tmp / "out.docx"
            mapping = tmp / "map.tsv"
            mapping.write_text("9\t中文一\n", encoding="utf-8")
            proc = run(src, mapping, out, mode="replace")
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("超出", proc.stderr)

            mapping.write_text("0\t中文一\n0\t中文二\n", encoding="utf-8")
            proc = run(src, mapping, out, mode="replace")
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("重复", proc.stderr)

    def test_rejects_missing_mapping_unless_explicitly_allowed(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            src = tmp / "in.docx"
            build_docx(src, ["English one", "English two"])
            out = tmp / "out.docx"
            mapping = tmp / "map.tsv"
            mapping.write_text("0\t中文一\n", encoding="utf-8")

            proc = run(src, mapping, out, mode="replace")
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("缺少映射", proc.stderr)

            proc = run(src, mapping, out, mode="replace", allow_partial=True)
            self.assertEqual(proc.returncode, 0, proc.stderr)


class FormattingTest(unittest.TestCase):
    def test_append_clone_drops_external_objects_but_keeps_run_format(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            src = tmp / "in.docx"
            doc = Document()
            paragraph = doc.add_paragraph()
            paragraph.add_run("English ")
            bold = paragraph.add_run("bold")
            bold.bold = True
            p = paragraph._p
            bookmark = OxmlElement("w:bookmarkStart")
            bookmark.set(qn("w:id"), "1")
            bookmark.set(qn("w:name"), "source-anchor")
            p.insert(0, bookmark)
            end = OxmlElement("w:bookmarkEnd")
            end.set(qn("w:id"), "1")
            p.append(end)
            doc.save(str(src))

            mapping = tmp / "map.tsv"
            mapping.write_text("0\t中文译文\n", encoding="utf-8")
            out = tmp / "out.docx"
            proc = run(src, mapping, out, mode="append")
            self.assertEqual(proc.returncode, 0, proc.stderr)

            result = Document(str(out))
            paragraphs = [p for p in result.paragraphs if p.text.strip()]
            self.assertEqual([p.text for p in paragraphs], ["English bold", "中文译文"])
            clone = paragraphs[1]._p
            self.assertEqual(clone.findall(".//" + qn("w:bookmarkStart")), [])
            self.assertEqual(clone.findall(".//" + qn("w:bookmarkEnd")), [])
            self.assertTrue(clone.find(".//" + qn("w:b")) is not None)

    def test_append_disables_direct_and_style_numbering(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            src = tmp / "in.docx"
            doc = Document()
            paragraph = doc.add_paragraph("English clause")
            ppr = paragraph._p.get_or_add_pPr()
            numpr = OxmlElement("w:numPr")
            num_id = OxmlElement("w:numId")
            num_id.set(qn("w:val"), "2")
            numpr.append(num_id)
            ppr.append(numpr)
            doc.save(str(src))

            mapping = tmp / "map.tsv"
            mapping.write_text("0\t中文条款\n", encoding="utf-8")
            out = tmp / "out.docx"
            proc = run(src, mapping, out, mode="append")
            self.assertEqual(proc.returncode, 0, proc.stderr)

            result = Document(str(out))
            clone = [p for p in result.paragraphs if p.text.strip()][1]._p
            num_id = clone.find(".//" + qn("w:numId"))
            self.assertIsNotNone(num_id)
            self.assertEqual(num_id.get(qn("w:val")), "0")

    def test_source_font_is_preserved_and_explicit_font_is_applied(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            src = tmp / "in.docx"
            doc = Document()
            run_obj = doc.add_paragraph().add_run("English one")
            run_obj.font.name = "Original Font"
            run_obj._element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:eastAsia"), "Original East Asia")
            doc.save(str(src))
            mapping = tmp / "map.tsv"
            mapping.write_text("0\t中文一\n", encoding="utf-8")

            preserved = tmp / "preserved.docx"
            proc = run(src, mapping, preserved, mode="replace", font="source")
            self.assertEqual(proc.returncode, 0, proc.stderr)
            fonts = Document(str(preserved)).paragraphs[0]._p.findall(".//" + qn("w:rFonts"))
            self.assertEqual(fonts[0].get(qn("w:eastAsia")), "Original East Asia")

            explicit = tmp / "explicit.docx"
            proc = run(src, mapping, explicit, mode="replace", font="Chosen Font")
            self.assertEqual(proc.returncode, 0, proc.stderr)
            fonts = Document(str(explicit)).paragraphs[0]._p.findall(".//" + qn("w:rFonts"))
            self.assertEqual(fonts[0].get(qn("w:eastAsia")), "Chosen Font")
            self.assertEqual(fonts[0].get(qn("w:ascii")), "Chosen Font")

    def test_auto_font_keeps_source_for_latin_target(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            src = tmp / "in.docx"
            doc = Document()
            run_obj = doc.add_paragraph().add_run("Chinese text")
            run_obj._element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:ascii"), "Original Latin")
            doc.save(str(src))
            mapping = tmp / "map.tsv"
            mapping.write_text("0\tTranslated English\n", encoding="utf-8")
            out = tmp / "out.docx"

            proc = run(src, mapping, out, mode="replace", font="auto")
            self.assertEqual(proc.returncode, 0, proc.stderr)
            fonts = Document(str(out)).paragraphs[0]._p.findall(".//" + qn("w:rFonts"))
            self.assertEqual(fonts[0].get(qn("w:ascii")), "Original Latin")


if __name__ == "__main__":
    unittest.main()
