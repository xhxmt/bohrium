# 科研绘图 S06 规范导出与文件检查 Skill：`figure-export-preflight`

赛题：科研绘图 S06 规范导出与文件检查（`challenge-aa714625`）。入口 [`SKILL.md`](SKILL.md)，脚本 `export_artwork.py`（包根目录，题面要求的调用入口）。

## 用途
按期刊/印刷技术要求，把已有 matplotlib 作图脚本的图稿导出为指定的 TIFF、PDF 或 EPS（物理尺寸、分辨率、颜色模式、压缩、字体嵌入、透明度、最小线宽、文件大小），并对真实生成的文件逐项实测、给出可信的预检报告。真实痛点：预览正常但导出后边缘文字被裁、符号缺失、字体未嵌入、线宽过细、尺寸与 dpi 不符、报告数字照抄要求而非实测。

不处理：不新增科学数据分析、不重新设计科研内容；未在外部软件中实测的兼容性不作声明；不把改 dpi 标签或插值放大说成恢复原生分辨率。

## 依赖
- Python 3.8+ 标准库即可运行核心流程（无需 python-pptx / pip）。SVG 渲染器任选其一用于 PNG 预览：cairosvg / rsvg-convert / inkscape / LibreOffice（缺失时只交付 SVG 并说明）。
- 实际可用的工具会被检测并写入输出记录。

## 工作流程
1) 读 case、要求 JSON 与作图脚本；2) `python3 export_artwork.py <要求.json> <作图脚本.py> <输出目录>` 一次完成：解析要求（多种键名与单位）→ 固定物理尺寸并用 constrained 布局保证内容不出画布 → 抬升过细线宽、按需扁平化透明度、Type42 字体嵌入 → 导出（TIFF 走 Pillow 精确像素与标签；EPS 颜色操作符换算 CMYK/灰度；PDF 的 CMYK/转曲用 ghostscript）→ 从文件读回实测并渲染检查；3) 阅读 preflight.json 处理失败项（能修则修、不能则如实说明）；4) result.json。

## 命令
见 `references/` 下的命令表与规则文档；最小示例见 `examples/`（内容为虚构 EXAMPLE），自测 `python3 tests/selftest.py`。

## 输出
`/app/output/result.json`（保留 case.json 的全部 output_contract 字段与 case_id，状态如实）以及题目要求的成品文件、检查记录、来源映射与复跑脚本。

## 限制
所有自动判断（溢出估算、OCR 定位、颜色吸附、裁图框）都是启发式，均写入记录供人工复核；无法完成的项目列入 exceptions，不伪造。

## 维护
版本 1.0.0（2026-12）。MIT 许可。
