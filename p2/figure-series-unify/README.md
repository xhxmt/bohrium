# 科研绘图 G01 系列图的素材与风格统一 Skill：`figure-series-style-unify`

赛题：科研绘图 G01 系列图的素材与风格统一（`challenge-c6011c12`）。入口 [`SKILL.md`](SKILL.md)，脚本 `scripts/svgseries.py`。

## 用途
让一篇论文或一套汇报中的多张科研插图共享同一套视觉规则：同类对象用同一批准素材，配色、字体、字号、线宽、术语统一；新增或替换图稿时能沿用同一配置。真实痛点：同一个试管/仪器在不同图里画法不同、配色和字体各异，加一张图又要手工对齐风格，且容易误改科学内容。

不处理：不改动科学内容（数值、单位、标注、关系）、不重新设计图的结构与数据、不做照片级渲染。

## 依赖
- Python 3.8+ 标准库即可运行核心流程（无需 python-pptx / pip）。SVG 渲染器任选其一用于 PNG 预览：cairosvg / rsvg-convert / inkscape / LibreOffice（缺失时只交付 SVG 并说明）。
- 实际可用的工具会被检测并写入输出记录。

## 工作流程
1) 读 case/manifest，列出系列图、style.json、素材映射与术语表；2) `inspect` 汇总每张图的配色、字体、字号、线宽、文字、对象标识，找出不一致；3) partial result；4) 必要时补充显式颜色映射/对象别名；5) `unify` 一次改写全部图：颜色按显式映射或调色板就近吸附（CIE ΔE），字体统一，字号按每张图内的角色（标题/标签/注释）映射到样式阶梯，线宽按轮廓/连线分类，术语规范化，按素材映射把对象替换为批准素材（按原包围盒等比缩放居中）；6) `check`：调色板合规、单一字体、字号阶梯、线宽集合、素材使用、原始文字与数值全部保留；7) `render` 预览 PNG；8) result.json + 可复用 series_config.json。

## 命令
见 `references/` 下的命令表与规则文档；最小示例见 `examples/`（内容为虚构 EXAMPLE），自测 `python3 tests/selftest.py`。

## 输出
`/app/output/result.json`（保留 case.json 的全部 output_contract 字段与 case_id，状态如实）以及题目要求的成品文件、检查记录、来源映射与复跑脚本。

## 限制
所有自动判断（溢出估算、OCR 定位、颜色吸附、裁图框）都是启发式，均写入记录供人工复核；无法完成的项目列入 exceptions，不伪造。

## 维护
版本 1.0.0（2026-12）。MIT 许可。
