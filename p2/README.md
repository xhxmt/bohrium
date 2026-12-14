# 第二期（北化分站 p2：科研数据分析 / 科研绘图 / 学术 PPT）

| 目录 | 题目 | 入口 |
|---|---|---|
| [`data-cleaning/`](data-cleaning/) | 科研数据清洗与处理（`challenge-a0e888fa`） | [`SKILL.md`](data-cleaning/SKILL.md) |
| [`data-statistics/`](data-statistics/) | 统计分析与结果解读（`challenge-c0e1e220`） | [`SKILL.md`](data-statistics/SKILL.md) |
| [`data-visualization/`](data-visualization/) | 科研数据可视化（`challenge-9562cc8d`） | [`SKILL.md`](data-visualization/SKILL.md) |
| [`data-pipeline/`](data-pipeline/) | 多步骤数据分析 Agent（`agent-6aefb2fd`） | [`SKILL.md`](data-pipeline/SKILL.md) |

四个数据题共用标准库实现的 `dakit`（`scripts/dakit.py`），各自的 SKILL.md 给出本题工作流。
| [`ppt-paper-to-slides/`](ppt-paper-to-slides/) | 论文转学术 PPT（`ppt-c7b80f0d`） | [`SKILL.md`](ppt-paper-to-slides/SKILL.md) |
| [`ppt-generate-edit/`](ppt-generate-edit/) | 学术 PPT 生成与编辑（`ppt-6ad93034`） | [`SKILL.md`](ppt-generate-edit/SKILL.md) |
| [`ppt-template-adapter/`](ppt-template-adapter/) | 学术 PPT 模板与格式适配（`ppt-710fbc72`） | [`SKILL.md`](ppt-template-adapter/SKILL.md) |
| [`figure-label-fix/`](figure-label-fix/) | 科研绘图 G04 文字修正与中英双语排版（`challenge-f2630d48`） | [`SKILL.md`](figure-label-fix/SKILL.md) |
| [`figure-series-unify/`](figure-series-unify/) | 科研绘图 G01 系列图的素材与风格统一（`challenge-c6011c12`） | [`SKILL.md`](figure-series-unify/SKILL.md) |
| [`figure-export-preflight/`](figure-export-preflight/) | 科研绘图 S06 规范导出与文件检查（`challenge-aa714625`） | [`SKILL.md`](figure-export-preflight/SKILL.md) |

三个 PPT 题共用标准库实现的 `pptkit`（无需 python-pptx）；绘图题分别为 `relabel.py`、`svgseries.py`、`export_artwork.py`。
