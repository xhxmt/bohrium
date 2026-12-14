# 学术 PPT 模板与格式适配 Skill：`academic-pptx-template-adapter`

赛题：学术 PPT 模板与格式适配（`ppt-710fbc72`）。入口 [`SKILL.md`](SKILL.md)，脚本 `scripts/pptkit.py`。

## 用途
把整套演示稿（或材料）迁移到指定学术模板：母版、版式、占位符、主题字体配色、页码页脚真实继承，内容 1:1 保留，导出 PDF 与 pptx 一致，并给出逐页偏差记录。真实痛点：内容被粘进默认模板而非真正继承版式、溢出靠压小字号、图片被拉伸、只改了前几页、导出后字体替换图片丢失。

不处理：适配模式不改写、不删减、不拆页（除非工单要求）；不做内容创作与润色。

## 依赖
- Python 3.8+ 标准库即可运行核心流程（无需 python-pptx / pip）。LibreOffice（导出 PDF，可选，缺失时输出明确标注的纯文本预览 PDF）、poppler（pdftotext/pdftoppm/pdfinfo/pdffonts）、Pillow（裁图与缩略图）。
- 实际可用的工具会被检测并写入输出记录。

## 工作流程
1) 读 case/workorder；2) `inspect` 目标模板与起始稿，`retemplate` 把每页按角色映射到目标版式（封面/章节/内容/两栏/仅标题/图片）并携带标题、正文层级、表格、图片、备注，列出未能携带项；3) partial result；4) 审核映射：1:1 保留页数、顺序、文字与备注，只换版式，溢出按字号阶梯降到下限仍溢出则记为例外；5) build→render→check→verify（源=起始稿）→diff；6) 全册一致性；7) 合同完整 result.json + reproduce.sh。

## 命令
见 `references/` 下的命令表与规则文档；最小示例见 `examples/`（内容为虚构 EXAMPLE），自测 `python3 tests/selftest.py`。

## 输出
`/app/output/result.json`（保留 case.json 的全部 output_contract 字段与 case_id，状态如实）以及题目要求的成品文件、检查记录、来源映射与复跑脚本。

## 限制
所有自动判断（溢出估算、OCR 定位、颜色吸附、裁图框）都是启发式，均写入记录供人工复核；无法完成的项目列入 exceptions，不伪造。

## 维护
版本 1.0.0（2026-12）。MIT 许可。
