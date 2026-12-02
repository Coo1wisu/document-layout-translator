from __future__ import annotations

from pathlib import Path
import tempfile

from PIL import Image, ImageDraw, ImageFont
from pypdf import PdfReader, PdfWriter
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas


HERE = Path(__file__).resolve().parent
DPI = 200
W, H = 1654, 2339
FONT = r"C:\Windows\Fonts\msyh.ttc"
FONT_BOLD = r"C:\Windows\Fonts\msyhbd.ttc"


def center(draw: ImageDraw.ImageDraw, y: int, text: str, size: int, bold: bool = False) -> None:
    font = ImageFont.truetype(FONT_BOLD if bold else FONT, size)
    box = draw.textbbox((0, 0), text, font=font)
    x = (W - (box[2] - box[0])) / 2
    draw.text((x, y), text, font=font, fill="black")


def text_at(
    draw: ImageDraw.ImageDraw,
    x: int,
    y: int,
    text: str,
    size: int,
    bold: bool = False,
) -> None:
    font = ImageFont.truetype(FONT_BOLD if bold else FONT, size)
    draw.text((x, y), text, font=font, fill="black")


def line(draw: ImageDraw.ImageDraw, points: list[tuple[int, int]], fill="black", width: int = 3) -> None:
    draw.line(points, fill=fill, width=width)


def make_page_image(page: int) -> Image.Image:
    image = Image.new("RGB", (W, H), "white")
    draw = ImageDraw.Draw(image)
    draw.rectangle([120, 120, W - 120, H - 120], outline="black", width=5)

    if page == 1:
        center(draw, 480, "环氧浇注干式变压器", 64, bold=True)
        center(draw, 650, "产品合格证明书", 54)
        text_at(draw, 500, 1240, "出厂序号", 40)
        text_at(draw, 500, 1380, "规格型号", 40)
        text_at(draw, 760, 1240, "DEMO-2026-001", 42)
        text_at(draw, 760, 1380, "SC11-100/10/0.4", 42)
        line(draw, [(750, 1295), (1320, 1295)], width=3)
        line(draw, [(750, 1435), (1320, 1435)], width=3)
        center(draw, 1960, "示例变压器制造有限公司", 50, bold=True)
    else:
        fonts = {
            "normal": ImageFont.truetype(FONT, 30),
            "bold": ImageFont.truetype(FONT_BOLD, 32),
        }
        rows = [210, 300, 390, 480, 570, 660]
        for y in rows:
            line(draw, [(150, y), (1500, y)], width=4)
        for x in (150, 430, 710, 990, 1250, 1500):
            line(draw, [(x, 210), (x, 660)], width=4)
        draw.text((180, 220), "1. 基本参数", font=fonts["bold"], fill="black")
        labels = [
            ("型号", "SC11-100/10/0.4"),
            ("额定容量", "100 kVA"),
            ("额定电压", "10/0.4 kV"),
            ("频率", "50 Hz"),
        ]
        for i, (label, value) in enumerate(labels):
            y = 300 + i * 90
            draw.text((180, y + 20), label, font=fonts["normal"], fill="black")
            draw.text((460, y + 20), value, font=fonts["normal"], fill="black")
        draw.text((760, 220), "2. 测量值", font=fonts["bold"], fill="black")
        draw.text((760, 315), "项目", font=fonts["bold"], fill="black")
        draw.text((1030, 315), "结果", font=fonts["bold"], fill="black")
        draw.text((760, 405), "电阻不平衡率", font=fonts["normal"], fill="black")
        draw.text((1050, 405), "0.25%", font=fonts["normal"], fill="black")
        draw.text((760, 495), "绝缘电阻", font=fonts["normal"], fill="black")
        draw.text((1030, 495), "2500 MΩ", font=fonts["normal"], fill="black")

        draw.ellipse([1040, 1120, 1360, 1440], outline=(210, 20, 20), width=9)
        seal_font = ImageFont.truetype(FONT_BOLD, 35)
        draw.multiline_text(
            (1084, 1170),
            "示例公司\n试验合格\n专用章",
            font=seal_font,
            fill=(210, 20, 20),
            spacing=12,
        )
        signature_font = ImageFont.truetype(r"C:\Windows\Fonts\segoesc.ttf", 48)
        draw.text((350, 1570), "Demo Sign", font=signature_font, fill="black")
        draw.text((150, 1650), "试验员", font=fonts["normal"], fill="black")
        draw.text((900, 1650), "日期", font=fonts["normal"], fill="black")
        draw.text((1020, 1638), "2026年11月10日", font=fonts["normal"], fill="black")
    return image


def write_pdf(path: Path, pages: list[Image.Image], add_text_layer: bool = False) -> None:
    if add_text_layer:
        with tempfile.TemporaryDirectory(prefix="fixture-") as temp_dir:
            base_path = Path(temp_dir) / "base.pdf"
            text_path = Path(temp_dir) / "text.pdf"
            write_pdf(base_path, pages)
            write_invisible_text_layer(text_path, pages)
            base_reader = PdfReader(str(base_path))
            text_reader = PdfReader(str(text_path))
            writer = PdfWriter()
            for base_page, text_page in zip(base_reader.pages, text_reader.pages):
                base_page.merge_page(text_page, over=True)
                writer.add_page(base_page)
            with path.open("wb") as stream:
                writer.write(stream)
        return

    c = canvas.Canvas(str(path), pagesize=(595.28, 841.89))
    for image in pages:
        c.drawImage(ImageReader(image), 0, 0, width=595.28, height=841.89)
        c.showPage()
    c.save()


def write_invisible_text_layer(path: Path, pages: list[Image.Image]) -> None:
    pdfmetrics.registerFont(TTFont("FixtureCJK", r"C:\Windows\Fonts\msyh.ttc", subfontIndex=0))
    c = canvas.Canvas(str(path), pagesize=(595.28, 841.89), pageCompression=1)
    def invisible_line(text: str, x_px: int, top_px: int, size_px: int) -> None:
        obj = c.beginText(
            x_px * 72 / DPI,
            841.89 - (top_px + size_px) * 72 / DPI,
        )
        obj.setFont("FixtureCJK", size_px * 72 / DPI)
        obj.setTextRenderMode(3)
        obj.textLine(text)
        c.drawText(obj)

    title_width = 840
    invisible_line("环氧浇注干式变压器", (W - title_width) // 2, 480, 64)
    invisible_line("产品合格证明书", 620, 650, 54)
    invisible_line("出厂序号", 500, 1240, 40)
    invisible_line("DEMO-2026-001", 760, 1240, 42)
    invisible_line("规格型号", 500, 1380, 40)
    invisible_line("SC11-100/10/0.4", 760, 1380, 42)
    invisible_line("示例变压器制造有限公司", 550, 1960, 50)
    c.showPage()

    invisible_line("1. 基本参数", 180, 220, 32)
    invisible_line("型号", 180, 320, 30)
    invisible_line("SC11-100/10/0.4", 460, 320, 30)
    invisible_line("额定容量", 180, 410, 30)
    invisible_line("100 kVA", 460, 410, 30)
    invisible_line("额定电压", 180, 500, 30)
    invisible_line("10/0.4 kV", 460, 500, 30)
    invisible_line("频率", 180, 590, 30)
    invisible_line("50 Hz", 460, 590, 30)
    invisible_line("2. 测量值", 760, 220, 32)
    invisible_line("项目", 760, 315, 32)
    invisible_line("结果", 1030, 315, 32)
    invisible_line("电阻不平衡率", 760, 405, 30)
    invisible_line("0.25%", 1050, 405, 30)
    invisible_line("绝缘电阻", 760, 495, 30)
    invisible_line("2500 MΩ", 1030, 495, 30)
    invisible_line("试验员", 150, 1650, 30)
    invisible_line("日期", 900, 1650, 30)
    invisible_line("2026年11月10日", 1020, 1638, 30)
    c.showPage()
    c.save()


def main() -> None:
    pages = [make_page_image(1), make_page_image(2)]
    write_pdf(HERE / "zh-certificate.pdf", pages, add_text_layer=True)
    pages[1].save(HERE / "zh-scan-page.png", dpi=(DPI, DPI))

    # Image-only PDF for the OCR/scan branch.
    scan = pages[1].convert("L").point(lambda value: 225 if value > 245 else value)
    write_pdf(HERE / "zh-scan.pdf", [scan])


if __name__ == "__main__":
    main()
