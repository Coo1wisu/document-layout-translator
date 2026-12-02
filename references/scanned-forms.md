# 扫描件与图片表单

OCR 后端与坐标要求见 [ocr-backends.md](ocr-backends.md)。

## 来源处理

先把扫描 PDF 按页面旋转属性渲染为正向图片。记录渲染 DPI、页面尺寸和图片像素尺寸；后续所有矩形都以统一的原始像素坐标或 point 坐标建立映射。

页面只有图片、没有文字层时，OCR 或视觉识读只负责生成候选文字和坐标，不能把未核对的结果直接当作完成。数字、编号、勾选项和手写内容逐项与源图核对。

## 保护对象

把 Logo、红色印章、手写签字、手写日期和手绘勾选标记列为保护区。保护区与翻译遮罩相交时停止当前页，调整遮罩，不覆盖原墨迹。

保护区只约束**相交的那一块**：把遮罩挪开、缩小或改用对照，不要让整页或整份文档因此降级。红章、签字、Logo 本身不属于「复杂背景」，表格和简单文字页仍然优先做坐标覆盖。

## 单元格安全间距

多行表格按“整个文字块”在单元格内垂直居中，不逐行靠上排。文字块上、下至少保留行高的 5%，窄行至少保留 2.5 point；左侧标签和勾选栏使用相同的视觉基线组。

当行高只能容纳一行英文时，先压缩措辞，再缩字。仍需保持可读时，说明版式无法在不改变原表结构的前提下完全容纳。

## 表格线归一化

扫描表格的原线常有倾斜、断点、重影和局部加粗。只补局部线段会留下明显粗细差异。采用以下顺序：

1. 建立完整的水平线和垂直线几何清单。
2. 在全部网格线上先铺白色清线带，覆盖原线及扫描抖动。
3. 清线带宽度按观测线宽和偏移量确定，通常为源线总宽度的两倍以上。
4. 用同一个线宽和同一种颜色重画全部内框线及外框。
5. 最后重新渲染整页，检查交点、短边和断线。

清线发生在绘制译文之前；最终表格线在译文之后重画。清线带应避开正文，若与文字相交则先调整文字块边距。

## 栅格清单

使用 `scripts/render_raster_overlay.py` 执行图片页覆盖。每个 `replacement`、`clear`、`protected` 和 `grid` 条目使用同一坐标系。

最小示例：

```json
{
  "version": 1,
  "page_size_points": [595.28, 841.89],
  "fonts": {
    "body": {"path": "C:/path/to/font.ttf", "index": 0}
  },
  "pages": [
    {
      "image": "page.png",
      "coordinate_width": 1654,
      "coordinate_height": 2339,
      "clear": [[322, 718, 1478, 1104]],
      "protected": [
        {"label": "signature", "box": [885, 1285, 1100, 1380]}
      ],
      "grid": {
        "horizontal": [470, 555, 640, 714, 1108, 1410, 1653, 1755, 1910],
        "vertical": [
          [133, 470, 1910],
          [317, 470, 1755],
          [1483, 470, 1910]
        ],
        "x_range": [133, 1483],
        "erase_band_px": 9,
        "line_width_px": 2,
        "min_row_padding_px": 4
      },
      "replacements": [
        {
          "box": [340, 753, 810, 790],
          "source": "示例文字",
          "text": "Sample text",
          "font": "body",
          "size_px": 18,
          "align": "left",
          "valign": "middle"
        }
      ]
    }
  ]
}
```

执行：

```text
python <skill-dir>/scripts/render_raster_overlay.py \
  --manifest manifest.json \
  --output translated.pdf \
  --preview-png page.png \
  --strict-layout
```

先用 `--dry-run` 检查页面、遮罩、保护区和网格配置。`clear` 或译文遮罩与 `protected` 相交时默认拒绝执行。`min_row_padding_px` 以坐标单位检查实际文字与上下行线的距离；`--strict-layout` 在间距不足时停止生成。
