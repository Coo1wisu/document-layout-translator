#!/usr/bin/env python3
"""生成「原文 + 译文」对照 PDF（左右或上下），用于扫描件或需要审阅的场景。

用法：
    python compose_bilingual.py --spec pages.json --out out.pdf \
        --font-body <正文.ttf|正文.ttc> [--font-head <标题.ttf|标题.ttc>] \
        [--mode auto|side|stack] [--source-label 原文] [--target-label 译文]

spec 结构：
    {
      "footer": "页脚左侧文案",
      "pages": [{"image": "page1.png", "text": "page1_zh.txt"}, ...]
    }

方向：
    --mode auto（默认）逐页按源图片宽高判断：宽 > 高 → side（左右），否则 → stack（上下）；
    同一文档允许横竖版逐页混排。显式 --mode side / --mode stack 覆盖自动判断。

字体：
    字体不再内置 Windows 路径。正文字体取 --font-body，未传时读环境变量 DLT_CJK_FONT；
    标题字体取 --font-head，未传时读 DLT_CJK_FONT_HEAD，仍缺省则复用正文字体。
    拿不到正文字体（或字体文件不存在）时报错退出，并提示如何指定。

页眉页脚：
    除 spec.footer 外，辅助文案只来自 --source-label（默认「原文」）与
    --target-label（默认「译文」），英文/日文交付时换成对应语言即可。

排版规则（与 references/output-modes.md 一致）：
  1. 字号在 8.0–10.0pt 之间取能放下的最大值；
  2. 行距 = clamp(1.5×字号, 可用高度/行数, 1.6×字号)，且不超过可用高度；
  3. 8.0pt + 1.5 行距仍放不下时拆页，页眉标注 (1/2)；
  4. 内容短于可用高度时整块垂直居中；
  5. 行首禁则：标点不落在行首。
"""

import argparse
import json
import os
import re
from dataclasses import dataclass
from pathlib import Path

from PIL import Image as PILImage
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4, landscape, portrait
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

SIZES = [10.0, 9.6, 9.2, 8.8, 8.4, 8.0]
MIN_SIZE = 8.0
LEAD_MIN, LEAD_MAX = 1.5, 1.6
GAP = 16
NO_LINE_START = r"^[，。、；：！？）》」』%,;:!?)]"

FONT_ENV_BODY = "DLT_CJK_FONT"
FONT_ENV_HEAD = "DLT_CJK_FONT_HEAD"
FONT_HINT = (
    "请用 --font-body 指定正文字体路径（.ttf/.ttc），或设置环境变量 "
    f"{FONT_ENV_BODY}；标题字体用 --font-head 或 {FONT_ENV_HEAD}"
    "（省略时复用正文字体）。"
)

PAGE_SIZES = {"side": landscape(A4), "stack": portrait(A4)}


@dataclass(frozen=True)
class Geometry:
    size: tuple
    text_w: float
    avail_h: float
    img_max_w: float
    img_max_h: float


def geometry_for(orient):
    W, H = PAGE_SIZES[orient]
    if orient == "side":
        return Geometry(
            size=(W, H),
            text_w=W * 0.5 - GAP - 28,
            avail_h=H - 48 - 44 - 8,
            img_max_w=W * 0.5 - 30,
            img_max_h=H - 92,
        )
    return Geometry(
        size=(W, H),
        text_w=W - 44,
        avail_h=H * 0.5 - 40,
        img_max_w=W - 44,
        img_max_h=H * 0.52 - 20,
    )


GEOMETRY = {orient: geometry_for(orient) for orient in PAGE_SIZES}


@dataclass
class PagePlan:
    source_index: int
    image: str
    orient: str
    img_w: int
    img_h: int
    size: float
    leading: float
    chunks: list


def tokens(line):
    return re.findall(r"[A-Za-z0-9][A-Za-z0-9.,;:()\[\]/%\-–—@&'\"+=]*|\s+|.", line)


def wrap(blocks, size, max_w, font):
    out = []
    for line in blocks:
        if not line.strip():
            out.append(("", True))
            continue
        buf = ""
        for tok in tokens(line):
            if pdfmetrics.stringWidth(buf + tok, font, size) > max_w and buf.strip():
                if re.match(NO_LINE_START, tok):
                    out.append((buf + tok, False))
                    buf = ""
                else:
                    out.append((buf, False))
                    buf = "" if tok.isspace() else tok
            else:
                buf += tok
        if buf:
            out.append((buf, False))
    return out


def height_of(lines, leading):
    return sum(leading * (0.5 if blank else 1.0) for _, blank in lines)


def plan_page(blocks, max_w, avail_h, font):
    for size in SIZES:
        lines = wrap(blocks, size, max_w, font)
        natural = LEAD_MIN * size
        if height_of(lines, natural) <= avail_h:
            lead = min(LEAD_MAX * size, avail_h / max(1, len(lines)))
            lead = max(natural, lead)
            return size, lead, [lines]
    size, lead = MIN_SIZE, LEAD_MIN * MIN_SIZE
    lines = wrap(blocks, size, max_w, font)
    chunks, cur, used = [], [], 0.0
    for item in lines:
        h = lead * (0.5 if item[1] else 1.0)
        if used + h > avail_h and cur:
            chunks.append(cur)
            cur, used = [], 0.0
        cur.append(item)
        used += h
    if cur:
        chunks.append(cur)
    return size, lead, chunks


def resolve_font(cli_value, env_name):
    value = (cli_value or "").strip()
    if value:
        return value
    value = os.environ.get(env_name, "").strip()
    return value or None


def register_fonts(ap, args):
    body_path = resolve_font(args.font_body, FONT_ENV_BODY)
    head_path = resolve_font(args.font_head, FONT_ENV_HEAD)
    if not body_path:
        ap.error(f"缺少正文字体。{FONT_HINT}")
    if not head_path:
        head_path = body_path
    for role, path in (("正文", body_path), ("标题", head_path)):
        if not Path(path).is_file():
            ap.error(f"{role}字体文件不存在：{path}。{FONT_HINT}")
    try:
        pdfmetrics.registerFont(TTFont("Body", body_path, subfontIndex=0))
        if head_path == body_path:
            pdfmetrics.registerFont(TTFont("Head", body_path, subfontIndex=0))
        else:
            pdfmetrics.registerFont(TTFont("Head", head_path, subfontIndex=0))
    except Exception as exc:  # noqa: BLE001 - surface the font problem with guidance
        ap.error(f"字体加载失败（正文 {body_path} / 标题 {head_path}）：{exc}。{FONT_HINT}")


def plan_pages(pages, requested_mode, body_font):
    plans = []
    for source_index, page in enumerate(pages, 1):
        if "image" not in page or "text" not in page:
            raise ValueError(f"spec 的 pages[{source_index}] 缺少 image 或 text 字段")
        image = page["image"]
        with PILImage.open(image) as img:
            img_w, img_h = img.size
        if requested_mode == "auto":
            orient = "side" if img_w > img_h else "stack"
        else:
            orient = requested_mode
        geo = GEOMETRY[orient]
        blocks = Path(page["text"]).read_text(encoding="utf-8").split("\n")
        size, leading, chunks = plan_page(blocks, geo.text_w, geo.avail_h, body_font)
        plans.append(
            PagePlan(
                source_index=source_index,
                image=image,
                orient=orient,
                img_w=img_w,
                img_h=img_h,
                size=size,
                leading=leading,
                chunks=chunks,
            )
        )
    return plans


def split_label(source_label, source_index, chunk_index, chunk_total):
    label = f"{source_label} {source_index}".strip()
    if chunk_total > 1:
        label += f" ({chunk_index}/{chunk_total})"
    return label


def main():
    ap = argparse.ArgumentParser(
        description="生成原文/译文对照 PDF；方向默认逐页跟随源图宽高。"
    )
    ap.add_argument("--spec", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument(
        "--mode",
        choices=["auto", "side", "stack"],
        default="auto",
        help="auto（默认）逐页按源图宽高选择；side=左右；stack=上下",
    )
    ap.add_argument(
        "--font-body",
        default=None,
        help=f"正文字体 .ttf/.ttc；未传时读环境变量 {FONT_ENV_BODY}",
    )
    ap.add_argument(
        "--font-head",
        default=None,
        help=f"标题字体 .ttf/.ttc；未传时读环境变量 {FONT_ENV_HEAD}，再缺省则复用正文字体",
    )
    ap.add_argument("--source-label", default="原文", help="页眉中的原文标签")
    ap.add_argument("--target-label", default="译文", help="页眉中的译文标签")
    args = ap.parse_args()

    register_fonts(ap, args)
    body, head = "Body", "Head"

    spec = json.loads(Path(args.spec).read_text(encoding="utf-8"))
    pages = spec["pages"]
    if not pages:
        ap.error("spec 的 pages 为空，无法生成对照 PDF。")
    footer = spec.get("footer", "")

    try:
        plans = plan_pages(pages, args.mode, body)
    except (OSError, ValueError) as exc:
        ap.error(str(exc))

    total = sum(len(plan.chunks) for plan in plans)
    first_w, first_h = GEOMETRY[plans[0].orient].size
    c = canvas.Canvas(args.out, pagesize=(first_w, first_h))
    drawn = 0

    for plan in plans:
        geo = GEOMETRY[plan.orient]
        W, H = geo.size
        scale = min(geo.img_max_w / plan.img_w, geo.img_max_h / plan.img_h)
        dw, dh = plan.img_w * scale, plan.img_h * scale

        for chunk_index, lines in enumerate(plan.chunks, 1):
            drawn += 1
            # Auto 模式允许逐页切换横竖版，因此每页都重新声明页面尺寸。
            c.setPageSize((W, H))

            label = split_label(
                args.source_label,
                plan.source_index,
                chunk_index,
                len(plan.chunks),
            )
            c.setFont(head, 7.5)
            c.setFillColor(HexColor("#666666"))
            c.drawString(22, H - 26, label)
            if chunk_index == 1:
                c.drawRightString(W - 22, H - 26, args.target_label)
            c.setStrokeColor(HexColor("#CCCCCC"))
            c.setLineWidth(0.5)
            c.line(22, H - 32, W - 22, H - 32)
            c.line(22, 30, W - 22, 30)
            c.setFont(head, 7)
            c.setFillColor(HexColor("#666666"))
            c.drawString(22, 18, footer)
            c.drawRightString(W - 22, 18, f"{drawn} / {total}")

            if plan.orient == "side":
                x0, y0 = 22, (H - dh) / 2 - 8
                tx, ty_top = W * 0.5 + GAP, H - 48
                ty_bottom = 44
            else:
                x0, y0 = (W - dw) / 2, H - dh - 44
                tx, ty_top = 22, H * 0.5 - 36
                ty_bottom = 44

            c.setStrokeColor(HexColor("#BBBBBB"))
            c.setLineWidth(0.4)
            c.drawImage(ImageReader(plan.image), x0, y0, dw, dh)
            c.rect(x0, y0, dw, dh, stroke=1, fill=0)

            total_h = height_of(lines, plan.leading)
            y = ty_top - max(0.0, (ty_top - ty_bottom - total_h) / 2)
            c.setFont(body, plan.size)
            c.setFillColor(HexColor("#000000"))
            for text, blank in lines:
                if blank:
                    y -= plan.leading * 0.5
                    continue
                c.drawString(tx, y, text)
                y -= plan.leading
            c.showPage()

    c.save()
    print(f"wrote {args.out} ({total} pages)")


if __name__ == "__main__":
    main()
