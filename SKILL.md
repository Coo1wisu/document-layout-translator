---
name: document-layout-translator
description: "Translate PDF, Office, HTML, Markdown, and image documents into the user's requested language while preserving page layout and protected artwork such as logos, stamps, and signatures. Chinese, English, and Japanese are the primary tested languages; other languages are supported when the host translation model and available fonts can handle them. Use when the user wants a translated document rather than plain text; do not use for ordinary text-only translation or when free reflow and redesign are acceptable."
compatibility: "Core instructions are host-neutral. PDF and raster renderers are tested on Windows with Python 3.10+, Pillow, ReportLab, pypdf, pdfplumber, python-docx, fontTools, and Poppler. Fonts and OCR engines are not bundled. DOCX can be edited with the included script; XLSX/PPTX native editing depends on host spreadsheet and presentation capabilities."
metadata:
  version: "0.6.1"
  whenToUse: "Use when the user asks to translate a document file (PDF, DOCX/XLSX/PPTX, HTML, scanned image) into any requested language and wants the original layout kept — tables aligned, logos/stamps/signatures untouched, numbers and part numbers unchanged. Chinese, English, and Japanese are the primary tested languages; verify font and text-shaping support for other scripts. Do not use when the user only needs the text content, or when a redesigned/reflowed output is fine."
  distilled-by: Codex
  source-project: document-layout-translation
  distilled-on: 2026-11-10
---

# document-layout-translator

## 目标

交付目标语言译稿，同时让原始文件继续充当版式和视觉的真实来源。成果必须保留页面结构、阅读顺序、表格关系，以及不应被翻译的标识、公式、Logo、印章和签字。

本 Skill 面向横向排版的 PDF、Word、Excel、PowerPoint、HTML、Markdown 和图片。中文、英文、日文是当前重点验证语言；其他语言需确认字体覆盖，复杂文字系统还需确认文字整形能力。它负责“保版式翻译”，不负责自由重排、重新设计或普通纯文本翻译。

## 开始前

先确认目标语言。用户已明确给出目标语言时直接开始；只有语言方向无法从请求中确定时才询问。

把以下对象列为首要保护内容：红章、签字、Logo、照片、二维码、条形码、证书编号、型号、单位、标准号、日期数字、公式和图表数据。用户指定的额外保护内容优先。

使用 `scripts/preflight_document.py` 检查实际格式，不根据扩展名猜测。检查结果决定后续路线。

第一次使用前运行 `scripts/check_environment.py`。PDF 文字层使用 `--profile pdf`，扫描 PDF 使用 `--profile scan`，已栅格化图片使用 `--profile raster`。需要 OCR 时用 `--ocr-backend auto` 或指定 `tesseract`、`paddleocr`、`rapidocr`、`easyocr`、`xiaomi-ocr`。缺少必需项时先按输出提示安装，不要继续生成成品。

渲染前先运行 `python scripts/detect_fonts.py --text "<目标语言样本>"` 检查字形覆盖。PDF 清单生成与覆盖用 `--font PATH` 或 `DLT_CJK_FONT`，对照版用 `--font-body` / `--font-head` 或对应环境变量；DOCX 写回默认检测可用字体，检测不到时保留原字体并明确提示。字体不内置，缺失时不得静默当作可用。`DLT_CJK_FONT` 是兼容旧版本的变量名，接受覆盖目标语言的任意 TTF/TTC。

## 选择路线

| 源文件 | 处理路线 |
| --- | --- |
| DOCX | 用 `docx_translate_apply.py` 原生编辑并交付 DOCX；单语种默认替换，多语种对照文件段后追加 |
| XLSX、PPTX | 使用宿主表格/演示能力原生编辑并交付原格式；不套用 DOCX 段落追加脚本 |
| 有文字层的 PDF | 以原 PDF 为底稿，做坐标级文字覆盖 |
| 扫描型 PDF 或图片（表格、表单、简单文字页） | 栅格化后做坐标覆盖；红章、签字、Logo 记为保护区，不因此降级 |
| 扫描型 PDF 或图片（复杂图像、大幅装饰、明显底纹、背景压字） | 改成原文与译文的对照版 |
| HTML、Markdown | 在结构层修改内容，再按原页面尺寸打印 |
| 旧版 Office、未知或加密文件 | 先无损转换并验证结构；无法可靠读取时停止 |

具体格式规则见 [format-routing.md](references/format-routing.md)。
扫描表单另读 [scanned-forms.md](references/scanned-forms.md)。
交付形式（原位、覆盖、对照）见 [output-modes.md](references/output-modes.md)。

**先定输出模式再动手**：可编辑的源文件默认原位翻译；有文字层的 PDF 默认坐标覆盖；扫描件里表格、表单和简单文字页默认栅格覆盖，只有复杂图像、明显底纹或背景压字才降级为对照版。**红章、签字、Logo 属于保护区域，本身不是降级理由**。拿不到可靠文字坐标时不得假装能做覆盖，应降级对照或停止。

不要为了“先统一格式”而把最终版式转成 Markdown 再重建。Markdown 适合翻译草稿和文本校对，不能保存证书的单元格、坐标、印章和签字。

## 工作流

### 1. 预检与盘点

运行：

```text
python scripts/preflight_document.py <source-file> --json
```

确认文件格式、页数或工作表数量、是否存在文字层、是否加密。发现扫描页时，标记 OCR 需求，不要把空提取结果当成翻译完成。

完成标准：已确定文件路线，并列出所有必须原样保留的对象。

### 2. 建立翻译单元

一个翻译单元是一段可独立校对的语义内容，可以是一个标题、段落或表格单元格。为每个单元保留来源位置、源文、译文、字体角色、对齐方式和可用矩形。

表格按单元格翻译，不按整页文字流翻译。合并单元格、表头层级和单位列必须保留关系。编号、公式、型号、单位和标准号默认原样复制。

完成标准：每个可见源文都有对应译文或明确的“保持原文”标记。

### 3. 翻译并适配

使用目标语言的专业术语，同时遵守以下版面原则：

- 中文转日文通常长度接近，但仍需检查窄列和换行。
- 中文或日文转英文通常变长，优先换行，其次小幅缩字，避免压缩到不可读。
- 英文转中文通常变短，保持原对齐和行距，不无故放大。
- 其他语言按目标文字的典型长度和断行规则处理；RTL 或复杂文字必须先确认渲染器具备双向文本和 shaping 能力。
- 单词、编号和单位避免在中间断行。

语言与 QA 细节见 [localization-qa.md](references/localization-qa.md)。

硬规则（违反即判不合格）：

- 数字、编号、日期、金额、单位、型号、标准号一律**原样保留**，不得改写成占位符（如「〔数字请核对〕」）或自行换算；
- 禁止在正文出现 tokenizer 标记（`▁`、`Ġ`、`<0x..>`）、RTF 控制符（`\fs22`、`\bord1`）或字体名（宋体/黑体/PingFang）；
- 不得引入外部来源痕迹（维基、URL、「原始内容存档于」）；
- 交付前必须运行 `scripts/check_translation_output.py` 并通过，未通过不得交付。

完成标准：所有译文语义完整，技术术语一致，专有内容未被误译。

### 4. 渲染

DOCX 用 `scripts/docx_translate_apply.py` 写回，默认 `--mode auto`：

1. 源文件只有一种语言 → **替换原文**；有足够证据确认是多语种对照（如整份英文 + 越南文）→ **段后追加**；
2. 译文段只继承段落属性和首个文本 run 的字符格式，不复制书签、域、图形、批注、分页和超链接；
3. 追加段显式关闭直接编号和样式编号，避免条款编号被复制；
4. 译文与原文相同的段落（公司名、编号）跳过，不产生重复行；
5. `--font auto` 自动寻找覆盖目标字符的字体；找不到时保留源字体并提示。也可用 `--font source` 强制保留，或传明确的 Word 字体族名称；
6. 映射默认必须覆盖所有非空段落；只翻译部分段落时显式加 `--allow-partial-map`；
7. 输出默认拒绝覆盖已有文件；确需覆盖时显式加 `--overwrite`。

写回后运行交付体检；DOCX 追加模式使用 `--layout append`：

```text
python scripts/check_translation_output.py --source <源文件> --output <译稿> --layout append --keep-language none
```

XLSX、PPTX 继续使用宿主已有能力原生编辑。只有需要核对分页、跨页表格或版式时才临时导出 PDF 检查。PDF 文字层使用坐标覆盖：

1. 按 [pdf-overlay-manifest.md](references/pdf-overlay-manifest.md) 生成清单。
2. 先生成到新的输出文件，保持源文件不变。
3. 运行 `scripts/render_pdf_overlay.py`。
4. 原 PDF 作为底层；只覆盖译文区域，保护区域留在原页面对象中。

扫描页或图片页使用栅格覆盖：

1. 先按页面旋转属性输出正向图片。
2. 按 [scanned-forms.md](references/scanned-forms.md) 建立栅格清单。
3. 对完整表格先清线，再统一重画；文字块在单元格内整体居中。
4. 运行 `scripts/render_raster_overlay.py`，正常校验加 `--strict-layout`。

完成标准：输出文件可打开，页数和页面尺寸与源文件一致。

### 5. 校验与修正

将源文件和输出文件以相同 DPI 逐页渲染。检查：

- 每一页的文字没有缺失、重复、串栏或遮盖；
- 表格线连续且粗细一致；
- 文字在单元格内且没有被裁切；
- 目标语言字符全部真实显示；
- 保护区域的渲染结果与源文件一致；
- 编号、日期、单位、符号和数值没有变化。

只在失败的单元内调整大小、换行或坐标，然后重新渲染整页确认。表格线被遮罩影响时，使用清单中的 `normalize_grid` 按源坐标统一恢复。

完成标准：全部页面通过可视检查，保护对象未改变，没有未解释的差异。

### 6. 交付

输出使用独立文件名，不覆盖源文件。最终回复只报告交付文件、已完成的校验、无法验证的项目和必要的翻译说明。

## 停止条件

出现以下情况时停止并说明：

- 扫描页无法可靠 OCR；
- 文件加密且无法获得读取权限；
- 字体缺少目标语言字形；
- 页面含复杂旋转、竖排或当前流程未覆盖的版式；
- 用户要求保留手写签名等内容可检索，但又不接受图像覆盖层；
- 源文件的页码、页面尺寸或表格结构无法可靠恢复。

## 版本与更新

当前版本由 `package.json` 与本文 `metadata.version` 共同声明。

用户询问版本、或问“有没有新版本”时，运行：

```text
python scripts/check_update.py
```

脚本只依赖 Python 标准库，不写文件、不改动已安装的技能。退出码：0 已是最新，1 有新版本，2 检查失败（离线、证书或速率限制）。检查失败时如实说明网络不可用，不要凭记忆报版本号。

用户说“更新一下 / 升级这个技能”时，按这个顺序做：

1. 运行 `python scripts/update.py --check`，把当前版本、目标版本和安装方式告诉用户；
2. 有新版本时执行更新：
   - 若当前宿主提供插件/包管理器：走它的升级入口重新安装 `git+https://github.com/Coo1wisu/document-layout-translator.git#<新 tag>`，不要绕过管理器直接覆盖受管目录；
   - 否则运行 `python scripts/update.py --yes`；目录不是 git 仓库时加 `--force-copy`；
   - git 报证书错误时，先说明原因，再考虑 `--insecure-git`；
3. 更新后报告结果，并提醒用户：当前会话里的技能正文仍是旧内容，需要新开一轮对话或重载宿主才会生效。

不要替用户升级到 `main` 分支或未打 tag 的提交；只升到发布的 tag。

## 资源导航

- 需要按源文件格式选择处理方法时，读 [format-routing.md](references/format-routing.md)。
- 决定交付形式（原位 / 覆盖 / 对照）时，读 [output-modes.md](references/output-modes.md)。
- 处理文字层 PDF 或生成覆盖清单时，读 [pdf-overlay-manifest.md](references/pdf-overlay-manifest.md)。
- 进行翻译适配和最终视觉检查时，读 [localization-qa.md](references/localization-qa.md)。
- 处理扫描表单时，读 [scanned-forms.md](references/scanned-forms.md)。
- 选择或接入 OCR 后端时，读 [ocr-backends.md](references/ocr-backends.md)。
- 需要从 PDF 生成坐标清单草稿时，运行 `scripts/extract_pdf_text_chunks.py`。
- 需要按单元格合并碎片、生成覆盖清单骨架时，运行 `scripts/build_overlay_manifest.py`。
- 需要生成 PDF 覆盖层时，运行 `scripts/render_pdf_overlay.py`。
- 需要生成原文与译文的对照版时，运行 `scripts/compose_bilingual.py`。
- 需要处理扫描页或图片页时，运行 `scripts/render_raster_overlay.py`。
- 需要检查跨平台字体覆盖时，运行 `scripts/detect_fonts.py`。
- 需要把译文安全写回 DOCX 时，运行 `scripts/docx_translate_apply.py`。
- 需要在交付前检查结构、数字、重复、来源痕迹与页面尺寸时，运行 `scripts/check_translation_output.py`。
- 需要确认是否有新版本时，运行 `scripts/check_update.py`。
- 安装、依赖和兼容范围见 [README.md](README.md)。
