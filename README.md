<p align="center">
  <img src="./assets/readme/hero.svg" width="100%"
       alt="示意图：文档被翻译成目标语言后，表格结构与红色印章保持不变">
</p>

# Document Layout Translator

给 Agent 使用的多语言文档翻译技能。你只需指定目标语言，它会在尽量保留原页面、表格和阅读顺序的前提下完成翻译，并把红章、签字、Logo 等需要保护的视觉元素留在原位。

可处理 PDF、Word、Excel、PowerPoint、HTML、Markdown、扫描 PDF 和图片。日期、型号、标准号、公式和图表数据默认保持原样，不跟着正文一起改写。

## 为什么不只是翻译文字

普通翻译拿到的是文字，这个技能处理的是一整份版式文件：

- **先看懂文件再动手**：识别真实格式、页数、文字层和表格结构。
- **按单元格翻译**：合并单元格、表头和单位列不会因为文本流而错位。
- **不动原件里的关键内容**：红章、签字和 Logo 可以作为保护区，不必重新绘制。
- **做不下去就停下**：字体缺失、保护区冲突或译文为空时，不生成看似完成但不可靠的文件。
- **逐页检查成品**：比对表格线、文字溢出、缺字和保护区域。

## 语言能力

目标语言不是一张固定清单，流程会从你指定的语言出发：

- 中文、英文和日文目前验证得最完整，现有专项规则和测试也主要围绕这三种语言。
- 德语、法语、西班牙语等拉丁文字，以及俄语等西里尔文字，通常可以直接沿用现有的换行和缩字逻辑。
- 阿拉伯文、希伯来文等从右到左文字需要双向文本支持；印地语、泰文等复杂文字需要正确的文字整形。
- 渲染字体必须覆盖目标字符，复杂文字还需要渲染环境支持正确的文字整形。这两项不能只靠配置推断，交付前要逐页确认。

下面的德文示例只是展示扩展方向，不代表其他语言被排除在外。

## 三种交付模式

| 模式 | 适合什么 | 输出 |
|---|---|---|
| 原位翻译 | 可编辑的 DOCX、XLSX、PPTX | 保留可编辑性的目标语言文件 |
| 坐标覆盖 | 有文字层的 PDF；表格、表单或简单文字扫描件 | 版式一致的目标语言 PDF |
| 图文对照 | 复杂背景、大幅装饰、明显底纹，或需要人工审阅 | 左右 / 上下排版的原文与译文 PDF |

扫描件优先判断能否覆盖：

- 表格、表单、简单文字页：优先栅格覆盖。
- 复杂图像、明显底纹、复杂背景压字：降级为双语对照。
- 红章、签字、Logo 属于保护区，不是降级理由。
- 没有可靠文字坐标：不得强行覆盖。

完整规则见 [`references/output-modes.md`](references/output-modes.md)。

## 快速开始

通过 Skills CLI 安装：

```text
npx skills add Coo1wisu/document-layout-translator
```

也可以手动克隆到你所使用 agent 的技能目录，目录名保持 `document-layout-translator`：

```bash
git clone https://github.com/Coo1wisu/document-layout-translator.git \
  "<技能目录>/document-layout-translator"
```

Windows PowerShell：

```powershell
git clone https://github.com/Coo1wisu/document-layout-translator.git `
  "C:\path\to\agent\skills\document-layout-translator"
```

技能目录的位置由你使用的 agent 决定。安装后确认目录下有 `SKILL.md`，下文所有命令都在这个目录里执行。

手动克隆的目录带有 `.git`，可以直接用下文的更新命令升级；复制安装的目录需要重新拷贝，或者更新时加 `--force-copy`。需要固定版本时，在 `git clone` 时加 `--branch <tag>`，可用的版本见仓库的 [Tags 页面](https://github.com/Coo1wisu/document-layout-translator/tags)。

## 配置

本技能本身不需要 API Key。先检查目标语言字体是否齐全：

```text
python scripts/detect_fonts.py --text "<目标语言样本>"
```

使用 OCR 时，再按本机已有的后端设置连接方式。字体路径、字体族和 OCR 端点都通过命令参数或环境变量传入，包内不会保存你的本机配置。

## 更新

技能包内提供显式的版本检查和更新命令，不会在后台自动拉取：

```text
python scripts/check_update.py        # 只检查
python scripts/update.py --check     # 显示目标版本和安装方式
python scripts/update.py --yes       # 确认后更新到最新 tag
```

- 通过宿主自带的插件或包管理器安装时，优先使用管理器自己的升级入口。
- git 安装目录可以按 tag 更新；普通复制目录默认不会被覆盖，需要显式加 `--force-copy`。
- 更新后需要重载宿主或新开一轮对话，才能读到新版本正文。
- 网络、证书或限流导致检查失败时，脚本会直接说明原因，不会猜测远端版本。

## 安装依赖

```text
python -m pip install -r requirements.txt
```

然后按输入类型检查环境：

```text
# 有文字层的 PDF
python scripts/check_environment.py --profile pdf

# 扫描 PDF
python scripts/check_environment.py --profile scan

# 已经栅格化的图片
python scripts/check_environment.py --profile raster

# DOCX 写回与字体检查
python scripts/check_environment.py --profile docx
```

需要 OCR 后端时：

```text
python scripts/check_environment.py --profile scan --ocr-backend auto
```

也可以指定 `tesseract`、`paddleocr`、`rapidocr`、`easyocr` 或 `xiaomi-ocr`。后端取舍见 [`references/ocr-backends.md`](references/ocr-backends.md)。

### 必要依赖

| 组件 | 用途 |
|---|---|
| Python 3.10+ / Pillow / pypdf / pdfplumber / ReportLab | PDF 分析、渲染和质检 |
| python-docx / fontTools | DOCX 写回、字体族读取与字形覆盖检查 |
| Poppler (`pdftoppm`, `pdfinfo`) | PDF 逐页转图和视觉检查 |
| 目标语言字体 | PDF 流程必须显式指定；DOCX 默认检测或保留源字体，包内不附带字体 |
| 可选 OCR | 扫描件文字提取；也可由具备视觉能力的 Agent 识读 |
| 宿主 Office 能力 | XLSX / PPTX 原位编辑 |

字体的命令参数和环境变量：

| 脚本 | 参数 | 环境变量 |
|---|---|---|
| `build_overlay_manifest.py` | `--font PATH` | `DLT_CJK_FONT` |
| `render_pdf_overlay.py` | `--font PATH` | `DLT_CJK_FONT` |
| `compose_bilingual.py` 正文 | `--font-body PATH` | `DLT_CJK_FONT` |
| `compose_bilingual.py` 标题 | `--font-head PATH` | `DLT_CJK_FONT_HEAD` |
| `docx_translate_apply.py` | `--font auto/source/字体族` | 自动检测或保留源字体 |

`DLT_CJK_FONT` 和 `DLT_CJK_FONT_HEAD` 是为兼容旧版本保留的变量名，并不限制只能使用中文或 CJK 字体。传入能覆盖目标语言的任意 TTF/TTC 即可。

## 工作原理

```text
源文件
  → 格式识别与文字层检查
  → 标题 / 段落 / 表格单元建模
  → 翻译与版式适配
  → 原生编辑 / 坐标覆盖 / 双语对照
  → 逐页视觉验收
```

对于文字层 PDF：

```text
python scripts/build_overlay_manifest.py --pdf in.pdf --out manifest.json \
  --font /path/to/font.ttc

python scripts/render_pdf_overlay.py --source in.pdf --manifest manifest.json \
  --output out.pdf
```

清单生成不会代填译文。存在未翻译项时，`text` 会保持为空、`status` 标记为 `incomplete`，命令默认失败；补全清单后才能继续渲染。

扫描件则先用 `preflight_document.py` 检查文字层，再决定路线：

- 简单表格或表单：导成正向图片，使用 `render_raster_overlay.py` 覆盖。
- 复杂背景：每页导出图片，使用 `compose_bilingual.py` 生成对照版。

DOCX 写回：

```text
python scripts/docx_translate_apply.py \
  --docx in.docx --map translations.tsv --out out.docx --mode auto

python scripts/check_translation_output.py \
  --source in.docx --output out.docx --layout auto
```

`auto` 在单语种文件中替换原文，在确认是多语种对照时于原段后追加译文。输出默认拒绝覆盖已有文件；确实需要时加 `--overwrite`。

## 安全与可验证性

- 源文件始终保持不变，已有输出默认不会被覆盖。
- 覆盖清单使用临时文件加原子替换。
- `mask=true` 且译文为空时，PDF 与栅格渲染器都会拒绝执行。
- 保护区域和替换遮罩相交时默认报错。
- 双语版默认按源页方向自动选择左右或上下，并可显式覆盖。
- 每次渲染完成后，都建议逐页检查表格线、文字溢出、缺字和保护对象。

## 使用

```text
把这份中文产品验收单翻译成英文，保持原版式，签字和印章不要改动。
```

```text
把附件日文规格书翻成中文，型号、单位和标准编号保持原样。
```

```text
把这份扫描版中文表格翻成日文。先判断是否适合覆盖，复杂页再降级为双语对照。
```

```text
把这份中文合同翻成德文，保持表格和签章位置不变。
```

## 测试

```text
npm test
```

测试会自动选择可用的 Python 3，并依次运行 Python 与 Node 测试。涉及字体的用例需要设置 `DLT_CJK_FONT`。

当前测试覆盖：

- 跨平台字体候选、字形覆盖和推荐选择；
- DOCX 单语替换、多语追加、字体保留、编号与外部对象清理；
- DOCX 覆盖保护、无效映射和重复序号；
- 追加结构对齐、数字差异、保留语言和页面尺寸检查；
- 缺术语、完整术语和允许不完整清单；
- 空译文渲染阻断；
- 字体参数与环境变量；
- 覆盖清单防覆盖；
- 横竖页自动方向与混排；
- 长文本拆页；
- 技能加载与触发描述回退（`list()` / `get()`）。

## 已知限制

- 扫描件是否适合覆盖，取决于文字坐标和背景复杂度；拿不到可靠坐标时，只能转成双语对照或停止。
- 覆盖版是固定版式，译文不保证可检索或复制。
- 字体不随包分发，需要你自行提供覆盖目标语言的字体。
- DOCX 使用包内 `python-docx` 写回；XLSX、PPTX 依赖宿主已有的编辑能力。
- 复杂竖排、任意旋转、特殊矢量图形和非水平文字需要专门适配。
- 法律、认证、合同等正式文件仍需人工复核术语和法律责任。

## 更多文档

- [输出模式与路由](references/output-modes.md)
- [PDF 覆盖清单](references/pdf-overlay-manifest.md)
- [扫描表单处理](references/scanned-forms.md)
- [OCR 后端](references/ocr-backends.md)
- [翻译与视觉 QA](references/localization-qa.md)
- [源格式规则](references/format-routing.md)

## 隐私

脚本在本机运行，不上传文件，也不包含遥测或后台自动更新。宿主 Agent 如何读取和处理文档，取决于你所使用的宿主与模型服务。

## 许可

[MIT](LICENSE)
