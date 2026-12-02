# PDF 覆盖清单

## 坐标

`box` 使用 PDF point，原点在页面左上角，顺序为 `[left, top, right, bottom]`。从 PDF 提取工具取得坐标时保持同一坐标系。

可用 `scripts/extract_pdf_text_chunks.py` 生成草稿清单：

```text
python <skill-dir>/scripts/extract_pdf_text_chunks.py input.pdf draft.json \
  --font-path C:/path/to/font.ttf --protect-images
```

草稿按行和横向间隔拆分文字块。随后合并同一单元格或同一句子的碎片，填写 `text`，并按需要调整 `box`、字号和换行。不要直接使用未校对的草稿遮罩。

## 清单结构

```json
{
  "version": 1,
  "dpi": 300,
  "fonts": {
    "body": {"path": "C:/path/to/font.ttf", "index": 0},
    "bold": {"path": "C:/path/to/font-bold.ttf", "index": 0}
  },
  "pages": [
    {
      "index": 0,
      "normalize_grid": {
        "enabled": true,
        "line_width_pt": 0.96
      },
      "protected": [
        {"label": "red seal", "box": [378, 619, 473, 669]}
      ],
      "replacements": [
        {
          "box": [50, 60, 160, 75],
          "source": "基本参数",
          "text": "基本仕様",
          "font": "body",
          "size": 11.5,
          "align": "center",
          "valign": "middle",
          "mask": true
        }
      ]
    }
  ]
}
```

页面 `index` 从 0 开始。`fonts` 中字体索引用于 TTC；普通 TTF 使用 0。字体路径来自当前运行环境，不写死到 Skill 中。

## 替换规则

- 一个 `replacement` 对应一个逻辑文字块或单元格。
- `source` 用于审计和定位；实际遮罩与绘制由 `box` 和 `text` 决定。
- `mask` 默认为 `true`。需要只绘制文字而保留已存在的线段或图形时设为 `false`。
- `align` 支持 `left`、`center`、`right`；`valign` 支持 `top`、`middle`、`bottom`。
- `leading` 是行距；省略时使用字号的 1.12 倍。
- 脚本会在超宽时缩小字体。窄列优先使用明确的换行，不要依赖无限缩字。

## 保护区域

把所有红章、签字、Logo、条码和用户要求保留的对象写入 `protected`。替换遮罩与保护区域相交时，脚本默认拒绝执行。只有确认遮罩不会改变保护对象时，才使用 `--allow-protected-overlap`。

保护区域也用于最终验收：源文件和输出文件在该矩形的渲染像素应一致。

## 表格线

仅对轴对齐的实线表格启用 `normalize_grid`。脚本读取源 PDF 中细矩形表示的边框，用统一宽度重画。它不处理斜线、曲线、手绘线或复杂矢量图案。

白色遮罩若接近表格线，开启此选项可恢复被遮掉的线段。输出仍要逐页检查，因为文字可能与边框相交。

## 执行

```text
python <skill-dir>/scripts/render_pdf_overlay.py \
  --source input.pdf \
  --manifest manifest.json \
  --output translated.pdf
```

先生成新文件。默认拒绝覆盖已有输出；明确需要更新时加 `--overwrite`。需要只验证清单时加 `--dry-run`。
