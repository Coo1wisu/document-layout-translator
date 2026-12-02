# Document Layout Translator

在中文、英文和日文之间翻译文档，并尽量保留原始页面、表格、阅读顺序和受保护的视觉对象。

适用于 PDF、Word、Excel、PowerPoint、HTML、Markdown、扫描 PDF 和图片。重点保护 Logo、红章、手写签字、日期、型号、标准号、公式及图表数据。

## 它做什么

输入一份文件并指定目标语言后，它会：

1. 识别真实文件格式，而不是只相信扩展名；
2. 判断是原生 Office、有文字层的 PDF，还是扫描件；
3. 按标题、段落和表格单元格建立翻译单元；
4. 生成新文件，不覆盖源文件；
5. 检查表格线、文本溢出、缺字和保护区域，并把无法核实的项目列出来。

支持中文、英文、日文三种语言互译。

## 安装

包发布在 npm 上，包名 `@kwisu/document-layout-translator`，安装不依赖任何本地仓库。

### DeepSeek Harness（插件）

插件页 →「添加插件」→ 输入包名：

```text
@kwisu/document-layout-translator
```

装上后技能名是 `document-layout-translator`，文件位于
`node_modules/@kwisu/document-layout-translator`。**下文所有命令都在这个目录里执行。**
若装完没有立即出现，重新加载插件页或重启宿主即可。

### 其他 agent

这些宿主直接读取技能目录。先用 npm 把包取下来，再把包目录复制到宿主的技能目录：

```bash
npm install --no-save @kwisu/document-layout-translator
cp -r node_modules/@kwisu/document-layout-translator "$AGENT_SKILL_DIR/"
```

Windows PowerShell：

```powershell
npm install --no-save @kwisu/document-layout-translator
Copy-Item -Recurse node_modules\@kwisu\document-layout-translator $env:AGENT_SKILL_DIR
```

`AGENT_SKILL_DIR` 指向你所使用宿主的技能根目录。常见宿主的默认位置、Windows 路径和免 `node_modules` 的装法，见 [references/install-hosts.md](references/install-hosts.md)。

复制后目录名应是 `document-layout-translator`，与 `SKILL.md` 里的技能名一致。

如果不想在本地留 `node_modules`，也可以直接取压缩包：

```bash
npm pack @kwisu/document-layout-translator
tar -xzf kwisu-document-layout-translator-*.tgz
# 解压出的 package/ 就是技能目录
```

包里只有技能文件（`SKILL.md`、`scripts/`、`references/`，以及 DSH 用的 `lib/` 和 `cordis.patch.yml`），**不含** Python 依赖、Poppler、OCR 引擎或字体，装完仍要执行下节的环境检查。

### 升级与卸载

- DSH：在插件页更新该插件；或先移除再按上面重新添加。
- 其他宿主：重新执行一遍安装命令覆盖复制即可。升级不会改动你本机的 Python 依赖和字体配置。
- 卸载：删除对应技能目录（DSH 则在插件页移除插件）。

## 更新

包内带一个只读的版本检查脚本，任何宿主都能直接运行：

```text
python scripts/check_update.py
```

输出当前版本、GitHub 上最新的 tag，以及是否可用。退出码：`0` 已是最新，`1` 有新版本，`2` 检查失败（离线、证书或速率限制）。加 `--json` 便于脚本解析，`--repo owner/name` 可指向镜像或 fork。

也可以让 agent 直接更新（脚本会判断安装方式）：

```text
python scripts/update.py --check   # 只看
python scripts/update.py --yes     # 有新版就更新
```

- git 安装的目录：取新 tag 并 checkout；
- 插件管理器装的目录：没有 `.git`，脚本默认不动文件，提示走插件页；确认要覆盖时加 `--force-copy`；
- DSH 建议直接用插件页升级，避免绕过 profile 的包管理。

手动升级：

- **DSH**：插件页重新添加新 tag 的地址；
- **其他 agent**：在技能目录里 `git fetch --tags && git checkout v<版本>`，或用 `git clone --branch v<版本>` 整体替换。

更新后当前会话里的技能正文仍是旧内容，新开一轮对话（DSH 重启插件）才会读到新版本。

检查脚本不写文件、不改动已安装内容，联网失败时如实报告，不会凭记忆给出版本号。

## 运行前检查

进入技能目录，安装 Python 依赖：

```text
python -m pip install -r requirements.txt
```

Windows 常用 `py -3`，macOS 和 Linux 常用 `python3`。

再按要处理的文件类型检查环境：

```text
# 有文字层的 PDF
python scripts/check_environment.py --profile pdf

# 扫描 PDF
python scripts/check_environment.py --profile scan

# 已栅格化的图片
python scripts/check_environment.py --profile raster
```

扫描件需要 OCR 时，可以让它自动发现本机已有的后端：

```text
python scripts/check_environment.py --profile scan --ocr-backend auto
```

也可以指定后端：

```text
python scripts/check_environment.py --profile scan --ocr-backend tesseract
python scripts/check_environment.py --profile scan --ocr-backend paddleocr
python scripts/check_environment.py --profile scan --ocr-backend rapidocr
python scripts/check_environment.py --profile scan --ocr-backend easyocr
python scripts/check_environment.py --profile scan --ocr-backend xiaomi-ocr --ocr-url http://127.0.0.1:8000/v1
```

检查结果会列出 Python、依赖包、Poppler、OCR 和字体的状态，缺失项附修复命令。缺必需项时不要继续出成品。

## 依赖

### Python

- Python 3.10 或更高版本
- Pillow
- pypdf
- pdfplumber
- ReportLab

完整版本约束见 `requirements.txt`。

### Poppler

PDF 逐页渲染和视觉检查需要 `pdftoppm` 与 `pdfinfo`。

- macOS：`brew install poppler`
- Debian/Ubuntu：`sudo apt-get install poppler-utils`
- Windows：安装 Poppler，并把其 `bin` 目录加入 `PATH`

### 字体

为避免分发版权受限字体，包内不包含任何字体文件，渲染前必须指定本机存在的 TTF/TTC。

| 脚本 | 参数 | 环境变量 |
|---|---|---|
| `build_overlay_manifest.py` | `--font PATH` | `DLT_CJK_FONT` |
| `render_pdf_overlay.py` | `--font PATH`（覆盖清单里的字体） | `DLT_CJK_FONT` |
| `compose_bilingual.py`（正文） | `--font-body PATH` | `DLT_CJK_FONT` |
| `compose_bilingual.py`（标题） | `--font-head PATH` | `DLT_CJK_FONT_HEAD` |

覆盖清单本身也带 `fonts` 字段，`--font` 用来临时替换清单里的字体。拿不到字体或文件不存在时脚本直接报错退出，不会回退到系统默认字体。

字体必须覆盖目标语言的全部字符；TTC 还需要正确的子字体索引。

- 英文：Arial、Liberation Sans、Noto Sans
- 中文：思源黑体、Noto Sans CJK SC、微软雅黑、宋体
- 日文：Yu Gothic、MS Gothic、Noto Sans CJK JP

### OCR

技能不内置 OCR，也不强制使用 Tesseract。扫描件可以由 Agent 直接读图，或接入 Tesseract、PaddleOCR、RapidOCR、EasyOCR、Xiaomi-OCR-0 及云 OCR。

OCR 结果必须带文字位置或至少区域坐标，纯文本结果不能用于保版式覆盖。各后端的取舍和限制见 `references/ocr-backends.md`。

Tesseract 是轻量兜底；复杂中文表格可以优先考虑 PaddleOCR、RapidOCR 或 Xiaomi-OCR-0。后者是 0.8B 的本地文档解析模型，推理环境较重，不属于默认依赖，细节见上述参考文档。

### Office 文件

DOCX、XLSX 和 PPTX 由宿主自带的文档、表格和演示能力处理，不依赖本包内的 PDF 渲染脚本。宿主没有相应能力时，只能识别格式，无法完成原生编辑和导出。

## 输出模式

同一个文件可能有三类交付，按「源文件能不能安全地改」选：

| 模式 | 产物 | 适用场景 |
|---|---|---|
| 原位翻译 | DOCX / PPTX / XLSX | 源文件可编辑，交付件需要继续修改 |
| 坐标覆盖 | 目标语言 PDF | 有文字层的 PDF；扫描件里的表格、表单、简单文字页 |
| 图文对照 | 左右 / 上下对照 PDF | 复杂图像、大幅装饰、明显底纹、背景压字的扫描页；或需要审阅对照 |

规则细节与排版参数见 `references/output-modes.md`。要点：

- 有文字层 PDF：多数页面有可用文字且保护对象不与文字框冲突时做覆盖，否则改为对照；
- 扫描件：**表格、表单、简单文字页优先栅格覆盖**；只有复杂图像、明显底纹或背景压字才降级对照；
- 红章、签字、Logo 是**保护区域**，可与覆盖共存，本身不是降级理由；
- 拿不到可靠文字坐标时不要强行覆盖，改为对照或停止。

### 覆盖链路的安全约束

- `build_overlay_manifest.py` 不会替未命中的条目猜译文：`text` 留空、`status` 标为 `incomplete`、退出码非零；确认要保留草稿时加 `--allow-incomplete`。
- 同一个脚本默认拒绝覆盖已有输出，需要时加 `--overwrite`；写入使用临时文件加原子替换。
- `render_pdf_overlay.py` 与 `render_raster_overlay.py` 遇到 `mask=true` 且 `text` 为空会拒绝渲染，避免把原文涂白。

## 命令行速查

```text
# 1. 生成覆盖清单骨架（按表格单元格合并碎片，表格外按行补漏）
python scripts/build_overlay_manifest.py --pdf in.pdf --out manifest.json \
  --font C:/Windows/Fonts/simsun.ttc --terms terms.json

# 2. 套用清单，生成目标语言 PDF
python scripts/render_pdf_overlay.py --source in.pdf --manifest manifest.json \
  --output out.pdf --font C:/Windows/Fonts/simsun.ttc

# 3. 需要对照版时：把每页导成图片，再合成
python scripts/compose_bilingual.py --spec pages.json --out bilingual.pdf \
  --font-body C:/Windows/Fonts/simsun.ttc

# 4. 扫描页走栅格覆盖
python scripts/render_raster_overlay.py --source page.png --manifest raster.json \
  --output page_zh.png
```

`pages.json` 的结构：

```json
{
  "footer": "APPENDIX B — BID FORM",
  "pages": [
    {"image": "p1.png", "text": "p1_zh.txt"},
    {"image": "p2.png", "text": "p2_zh.txt"}
  ]
}
```

对照版默认 `--mode auto`：横版页采用左右对照，竖版页采用上下对照，同一文档可以混排；`--source-label` 与 `--target-label` 可把页眉换成目标语言。

## 使用示例

```text
把这份中文产品验收单翻译成英文，保持原版式，签字和印章不要改动。
```

```text
把附件日文规格书翻成中文，型号、单位和标准编号保持原样。
```

```text
把这份混合中英文的 PDF 翻成日文，先检查字体和页面渲染能力。
```

文件是扫描件时，说明本机是否有 OCR 能力，更容易选对路线。

## 测试

```text
npm test
```

会先挑一个可用的 Python 3（`python3`、`py -3`、`python`，也可以用 `DLT_PYTHON` 指定），跑 Python 测试，再跑 Node 测试。两者都通过才会继续发布流程。

覆盖：清单生成（缺术语表、完整术语表、允许不完整、拒绝覆盖、字体缺失）、两个渲染器对空 `text` 的拒绝、双语排版（横竖自动方向、混排、强制方向、拆页、字体环境变量），以及 Provider 的 `list()` / `get()` 和 `whenToUse` 回退优先级。

测试需要本机有一个 CJK 字体。设好 `DLT_CJK_FONT` 时全部用例都会实际执行；没有字体时依赖字体的用例会跳过，CI 会把这种跳过视为失败。

## 隐私与边界

- 脚本在本机运行，不向第三方服务上传文件，也不含遥测或自动更新。
- 但宿主 Agent 会把文档内容读进上下文并交给模型处理，这部分行为取决于你所用的宿主和模型服务。
- 源文件保持不动，交付文件使用新名称。
- 用图像覆盖方式生成的译文是固定版式，不保证可复制或可检索。
- 法律、认证、合同等正式文件应由人工复核专业术语与法律责任。
- 复杂竖排、任意旋转、特殊矢量图形和非水平文字需要针对性的适配。

## 故障排查

先跑环境检查，再按输出安装缺失项。

- `ModuleNotFoundError`：执行 `python -m pip install -r requirements.txt`
- 找不到 `pdftoppm` / `pdfinfo`：安装 Poppler 并检查 `PATH`
- 提示字体未配置：用 `--font` 或 `DLT_CJK_FONT` 指向本机实际存在的字体
- 扫描页没有文字：配置 OCR，或换用具备可靠读图能力的 Agent
- Office 文件只能识别不能编辑：为宿主安装对应的文档、表格或演示能力
- 清单 `status` 为 `incomplete`：说明有未翻译条目，补齐 `text` 后再渲染

## 兼容性

核心 Python 脚本不依赖固定用户目录。当前流程已在 Windows 上完整实测；macOS 与 Linux 的脚本路径已尽量写成跨平台形式，但未做端到端实机验证；遇到问题请以 `check_environment.py` 的输出为准。

`SKILL.md` 只使用标准 frontmatter 字段（`name`、`description`、`compatibility`、`metadata`），可被严格校验的宿主直接读取。DSH 额外使用 `metadata.whenToUse` 作为触发提示；其他宿主读不到该字段时，Provider 会回退到 `description`，不影响技能可用性。

## 许可

MIT，见包内 `LICENSE`。
