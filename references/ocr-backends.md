# OCR 后端

## 输出契约

OCR 是可替换能力。后端应输出文本、置信度和页面坐标；只有纯文本而没有位置的结果不能直接用于保版式覆盖。

```json
{
  "text": "设备外观是否完好",
  "confidence": 0.97,
  "box": [100, 220, 520, 258],
  "layout": "text"
}
```

区域级坐标也可以接受，但需要在区域内继续细分文字或建立单元格映射。数字、型号、表格线和手写内容必须对照源图复核。

## 可选后端

| 后端 | 定位 | 坐标 | 主要代价 |
| --- | --- | --- | --- |
| Agent 视觉识读 | 低频、清晰扫描件 | 由 Agent 估计并核对 | 必须人工复核 |
| Tesseract | 轻量命令行兜底 | word/line box | 需要语言包；复杂版面较弱 |
| PaddleOCR | 中文和文档版面 | 文字框/区域 | Paddle 运行时较重 |
| RapidOCR | ONNX 离线 OCR | 文字框 | 模型和识别效果依版本而异 |
| EasyOCR | 多语言通用 OCR | 文字框 | 速度和资源占用较高 |
| Xiaomi-OCR-0 | 0.8B 文档解析模型 | 区域框、结构化 Markdown/表格 | 模型与推理运行时很重 |
| 云 OCR | 高精度托管服务 | 通常提供文字框/区域 | 文档上传、隐私、费用和网络依赖 |

## Xiaomi-OCR-0

上游：<https://github.com/xiaomi-research/Xiaomi-OCR-0>

该模型适合复杂文档、表格、公式和区域解析，许可证为 Apache-2.0。它不是轻量 OCR：

- Python 3.10 或更高版本。
- 需要本地 SGLang、vLLM，或实验性的 Ollama 后端；模型约 0.8B 参数。
- 常规印刷文档的 region 模式还需要 PaddlePaddle、PaddleX 和 PP-DocLayoutV3。
- 区域检测会返回 normalized `bbox_2d`；OCR 结果主要是结构化 Markdown/HTML/LaTeX，不会自动给出每个文字块的完整逐行映射。
- 当前 Skill 未捆绑该模型和 MCP 服务，也未完成端到端实机集成。

适合作为高精度可选后端；不建议作为默认安装依赖。需要时优先复用用户已有的 Xiaomi-OCR-0 MCP 服务，并通过 `--ocr-backend xiaomi-ocr --ocr-url http://127.0.0.1:8000/v1` 检查。

## 选择原则

1. 先用 Agent 视觉识读检查清晰度与版面。
2. 简单文字页优先 Tesseract 或 RapidOCR。
3. 中文复杂表格优先 PaddleOCR；有合适的本地模型服务时可用 Xiaomi-OCR-0。
4. 文档可上传且要求最高准确率时，经用户授权后使用云 OCR。
5. 任何后端的结果都不得跳过数字、名称、勾选项和保护区域复核。
