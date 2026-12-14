# SUBMISSION — 科研绘图 S06 规范导出与文件检查（challenge-aa714625）

## 好任务
按期刊/印刷技术要求，把已有 matplotlib 作图脚本的图稿导出为指定的 TIFF、PDF 或 EPS（物理尺寸、分辨率、颜色模式、压缩、字体嵌入、透明度、最小线宽、文件大小），并对真实生成的文件逐项实测、给出可信的预检报告。真实痛点：预览正常但导出后边缘文字被裁、符号缺失、字体未嵌入、线宽过细、尺寸与 dpi 不符、报告数字照抄要求而非实测。

不处理：不新增科学数据分析、不重新设计科研内容；未在外部软件中实测的兼容性不作声明；不把改 dpi 标签或插值放大说成恢复原生分辨率。

## 好作品
- 入口 `SKILL.md`：编号工作流（每步给出确切命令与产物路径）、时间闸门、Validation 清单、Failure modes 表。
- `export_artwork.py`（包根目录）：本作品原创的标准库实现脚本。
- `references/`：命令表与规则文档；`examples/`：虚构最小示例（标注 EXAMPLE）；`tests/selftest.py`：不依赖二进制样例的自测。

关键流程：1) 读 case、要求 JSON 与作图脚本；2) `python3 export_artwork.py <要求.json> <作图脚本.py> <输出目录>` 一次完成：解析要求（多种键名与单位）→ 固定物理尺寸并用 constrained 布局保证内容不出画布 → 抬升过细线宽、按需扁平化透明度、Type42 字体嵌入 → 导出（TIFF 走 Pillow 精确像素与标签；EPS 颜色操作符换算 CMYK/灰度；PDF 的 CMYK/转曲用 ghostscript）→ 从文件读回实测并渲染检查；3) 阅读 preflight.json 处理失败项（能修则修、不能则如实说明）；4) result.json。

方法上的改进：preflight.json 中每一项的 measured 都来自生成文件本身：TIFF 标签、PDF MediaBox 与解压内容流中的 w 操作符、pdffonts 嵌入列、颜色操作符与 SMask/CA，EPS 边界框与 setcmykcolor；渲染后检查外边框墨迹判断裁切；所有调整写入 export_log.json。

## 好效果
自测：同一 matplotlib 作图脚本按三份要求导出——85×60 mm、600 dpi、CMYK、LZW 的 TIFF（像素 2008×1417、dpi 标签、模式、压缩标签全部从文件读回核对）；180×100 mm、Type42 嵌入字体、最小线宽 0.25 mm 的 PDF（MediaBox、pdffonts 嵌入列、解压内容流中全部 w 操作符的最小值 0.709 pt 实测）；85×70 mm、CMYK、透明度扁平化的 EPS（BoundingBox、setcmykcolor、字体程序）。三份 preflight.json 均为 all_pass=true，并输出渲染预览检查边缘裁切。限制：PDF 的 CMYK/灰度转换与文字转曲需要 ghostscript；转换为设备级（无 ICC），已在报告中说明。

限制：以上为自建案例上的对照，不代表平台正式案例分数；评审为大模型盲评，存在波动。
