<p align="center">
  <img src="./assets/readme/hero.svg" width="100%"
       alt="Document Layout Translator converts a source document into the requested target language while preserving its table layout and red seal">
</p>

# Document Layout Translator

面向 Agent 的多语言保版式文档翻译技能。目标语言由用户指定，不限于中文、英文或日文；保留原始页面结构、表格关系、编号和受保护对象。

适用于 PDF、Word、Excel、PowerPoint、HTML、Markdown、扫描 PDF 和图片。重点保护 Logo、红章、手写签字、日期、型号、标准号、公式及图表数据。

## 为什么不是普通文档翻译

普通翻译通常只处理文字。这个技能把文档当作一个可验证的版面对象：

- **先识别再翻译**：判断真实格式、页数、文字层和表格结构。
- **按单元格翻译**：合并单元格、表头和单位列不会因文本流而错位。
- **保护原件**：红章、签字、Logo 等可以作为保护区域，不覆盖原墨迹。
- **失败即停止**：字体缺失、保护区域冲突或译文为空时拒绝生成误导性成品。
- **逐页验收**：检查表格线、文本溢出、缺字和保护区域。

## 语言能力

这不是只支持固定语言对的翻译器。工作流从用户指定的目标语言出发，不把中、英、日当成允许列表：

- 中文、英文、日文是当前完整验证语言，现有的专项规则和测试也以这三种语言为重点。
- 德语、法语、西班牙语等拉丁文字，以及俄语等西里尔文字，通常可以复用现有换行和缩字逻辑。
- 阿拉伯文、希伯来文等从右到左文字需要双向文本支持；印地语、泰文等复杂文字需要正确的 shaping。
- 渲染字体必须覆盖目标字符，复杂文字整形也必须由实际渲染环境支持；现有脚本不保证这两项自动成立，交付前必须逐页确认。

因此，示例中的德语等目标语言代表可扩展方向，不是另一套封闭语言清单。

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

### DeepSeek Harness

在插件页的「添加插件」里填仓库地址（带 tag，版本可固定）：

```text
git+https://github.com/Coo1wisu/document-layout-translator.git#v0.5.5
```

安装后文件位于 profile 的 `node_modules/@kwisu/document-layout-translator`，以下命令都在该目录执行。

> npm 上也有同名包，但发布节奏可能落后于仓库；以本仓库的 tag 为准。

### Codex、Claude Code 与其他 Agent

```bash
git clone --branch v0.5.5 https://github.com/Coo1wisu/document-layout-translator.git \
  "$AGENT_SKILL_DIR/document-layout-translator"
```

`AGENT_SKILL_DIR` 是宿主读取 Skill 的根目录。常见宿主的默认位置和 Windows 命令见 [`references/install-hosts.md`](references/install-hosts.md)。

克隆安装的目录带 `.git`，可以直接用下面的更新命令升级；复制安装的目录则需要重新拷贝或加 `--force-copy`。

## 配置

无需 API Key。需要配置的只有目标语言字体；使用 OCR 时按本机已有的后端设置。字体路径、OCR 端点和宿主技能目录都通过命令参数或环境变量传入，包内不保存用户配置。

## 更新

包内提供显式版本检查和更新命令，不会在后台自动拉取：

```text
python scripts/check_update.py        # 只检查
python scripts/update.py --check     # 显示目标版本和安装方式
python scripts/update.py --yes       # 确认后更新到最新 tag
```

- DSH 建议在插件页升级，避免绕过 profile 的包管理。
- git 安装目录可按 tag 更新；普通复制目录默认不覆盖，需显式加 `--force-copy`。
- 更新后需要重载宿主或新开一轮对话，才能读到新版本正文。
- 检查失败会如实报告网络、证书或限流问题，不猜测远端版本。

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
| Poppler (`pdftoppm`, `pdfinfo`) | PDF 逐页转图和视觉检查 |
| 目标语言字体 | 必须显式指定，包内不附带字体 |
| 可选 OCR | 扫描件文字提取；也可由具备视觉能力的 Agent 识读 |
| 宿主 Office 能力 | DOCX / XLSX / PPTX 原位编辑 |

字体的命令参数和环境变量：

| 脚本 | 参数 | 环境变量 |
|---|---|---|
| `build_overlay_manifest.py` | `--font PATH` | `DLT_CJK_FONT` |
| `render_pdf_overlay.py` | `--font PATH` | `DLT_CJK_FONT` |
| `compose_bilingual.py` 正文 | `--font-body PATH` | `DLT_CJK_FONT` |
| `compose_bilingual.py` 标题 | `--font-head PATH` | `DLT_CJK_FONT_HEAD` |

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

清单生成不会猜译文。存在未翻译项时，`text` 保持为空、`status` 为 `incomplete`，命令默认失败。补全清单后才能渲染。

对于扫描件，先用 `preflight_document.py` 检查文字层，再决定：

- 简单表格 / 表单：导成正向图片，使用 `render_raster_overlay.py`。
- 复杂背景：每页导出图片，使用 `compose_bilingual.py` 生成对照版。

## 安全与可验证性

- 源文件始终保持不变，默认拒绝覆盖已有输出。
- 覆盖清单使用临时文件加原子替换。
- `mask=true` 且译文为空时，PDF 与栅格渲染器都会拒绝执行。
- 保护区域和替换遮罩相交时默认报错。
- 双语版默认按源页方向自动选择左右或上下，并可显式覆盖。
- 所有渲染完成后都应逐页检查表格线、溢出、缺字和保护对象。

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

测试会自动选择可用 Python 3，运行 Python 与 Node 测试。涉及字体的用例需要设置 `DLT_CJK_FONT`。

当前测试覆盖：

- 缺术语、完整术语和允许不完整清单；
- 空译文渲染阻断；
- 字体参数与环境变量；
- 覆盖清单防覆盖；
- 横竖页自动方向与混排；
- 长文本拆页；
- DSH Provider 的 `list()` / `get()` 和触发描述回退。

## 已知限制

- 扫描件能否覆盖取决于文字坐标和背景复杂度；拿不到可靠坐标时只能转双语或停止。
- 覆盖版是固定版式，译文不保证可检索或复制。
- 字体不随包分发，需要用户提供覆盖目标语言的字体。
- Office 文件依赖宿主已有编辑能力。
- 复杂竖排、任意旋转、特殊矢量图形和非水平文字需要专门适配。
- 当前在 Windows 上完成完整实测；macOS 与 Linux 尚未做端到端实机验证。
- 法律、认证、合同等正式文件仍需人工复核术语与法律责任。

## 更多文档

- [安装到不同宿主](references/install-hosts.md)
- [输出模式与路由](references/output-modes.md)
- [PDF 覆盖清单](references/pdf-overlay-manifest.md)
- [扫描表单处理](references/scanned-forms.md)
- [OCR 后端](references/ocr-backends.md)
- [翻译与视觉 QA](references/localization-qa.md)
- [源格式规则](references/format-routing.md)

## 隐私

脚本在本机运行，不上传文件，也不包含遥测或自动更新。宿主 Agent 如何读取和处理文档，取决于所使用的宿主与模型服务。

## 许可

[MIT](LICENSE)
