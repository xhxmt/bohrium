# 科研数据可视化 Skill：`research-figure-from-data`

赛题：科研数据可视化（`challenge-9562cc8d`）。入口 [`SKILL.md`](SKILL.md)。

## 用途
把一份科研数据表做成可直接投稿/汇报的图件，同时交付绘图代码、图注和“图上每个元素都能对回源数据”的证据。真实痛点：图型与数据结构不匹配、截断柱状图基线、误差线不说明是 SD/SE/CI、配色在灰度和色觉障碍下不可分、分辨率与栏宽不合规、中文乱码、重跑得到另一张图。

不处理：不做实验设计、统计方法创新、图像后期美化和论文写作。

## 安装与依赖
- 放到 Agent 的 skills 目录（评测环境为 `/skills/weekly-skill`），无需安装：`scripts/dakit.py` + `scripts/dakit_core.py` 只依赖 Python 3.8+ 标准库。
- 有 scipy 时使用 scipy 的 Shapiro-Wilk / Tukey HSD / Wilcoxon，有 matplotlib 时出 PNG/SVG/PDF；缺失时自动降级（纯 Python 统计、SVG 回退）并在输出 `env` 字段中如实记录。
- 输入：CSV/TSV/TXT（分隔符、编码自动识别；无表头文件命名为 col_n）、XLSX（标准库解析）、JSON 记录、SQLite（只读，表名或 SELECT）。

## 用法
```sh
K=/skills/weekly-skill/scripts/dakit.py
python3 $K inventory --root /input --out /app/work/inventory.json
python3 $K profile data.csv --key sample_id --out profile.json
python3 $K rules-help                       # 清洗规则 schema
python3 $K clean data.csv --rules rules.json --outdir /app/output/cleaned
python3 $K compare cleaned.csv --value y --group g --out y_by_g.json
python3 $K plot cleaned.csv --kind box --y y --group g --ylabel "Y (unit)" --out-prefix /app/output/figures/y_by_g
python3 $K chartcheck /app/output/figures/y_by_g_spec.json
python3 $K result --case /input/case.json --base draft.json --out /app/output/result.json
```
完整命令表：[`references/dakit-commands.md`](references/dakit-commands.md)。每次调用自动追加到 `/app/output/reproduce.sh`，可整体复跑。

## 工作流程
1) 读题，记下目的（比较/分布/关系/趋势/构成）、栏宽、dpi、格式、语言；2) `inventory`+`profile`；3) partial result.json；4) 必要时 `clean`；5) 写 figure_plan.md（选型理由与被拒方案）；6) 需要时 `compare`/`corr` 支撑标注；7) `plot` 一次产出 PNG(≥300 dpi)+SVG(活文字)+PDF(嵌入字体)+spec.json+图注；8) `chartcheck` 从源数据重算每个绘制统计量并核对 dpi/英寸尺寸/字体；9) 合同完整 result.json。

## 输出
`/app/output/result.json`（逐字段保留 case.json 的 output_contract 键与 case_id，状态 complete/partial 如实填写，附异常、不确定性、待人工确认项与复现信息）、结果 JSON/CSV、图件、报告、`reproduce.sh`、`code/`（脚本副本）、`work_files/`（规则与模板）。

## 最小示例（EXAMPLE，非正式案例）
`sh examples/run_example.sh /tmp/out` 在虚构的 14 行实验记录上跑完 inventory → profile → clean → compare → plot → chartcheck；示意输出见 [`examples/example_output_excerpt.md`](examples/example_output_excerpt.md)。

## 自测
`python3 tests/selftest.py`：纯 Python 统计量与 scipy 参考值比对、清洗不变量（重复数、状态计数、单位换算与单位列同步）、乱码修复、日期不被误判为数字、图件 chartcheck。

## 限制
- 单位换算只按规则中显式给出的因子执行；规则未覆盖的拼写记为 unit_unknown。
- 事后比较在无 scipy 时用 Holm 校正的 Welch t 代替 Games-Howell/Tukey，并在 `method` 字段注明。
- 溢出/编码/重复等判定基于启发式，所有判定写入 flags 与 decision_log 供人工复核。

## 维护
版本 1.0.0（2026-12）。MIT 许可。问题与改进：GitHub 仓库 issue。

## 1.1.0 changes
- `dakit gain`: in-run fair comparison (naive reading of the same raw input vs the checked table), written to `gain_report.json/.md` and inlined in result.json.
- Reports follow the case language (Chinese case -> Chinese report).

## 1.2.0 changes
- Headerless files detected when the first row is mostly numeric (row kept); UCI iris/wine/concrete columns named from the UCI catalogue.
- Unquoted header cells split by commas inside parentheses are merged back.
- SQLite without a named table: auxiliary tables (notes/readme/metadata...) skipped, then most rows; choice recorded.
- `plot --group-bins N` / `--group-cuts a,b`: ordered groups from a continuous variable (binned table saved and reused by chartcheck and the redraw script).
- `plot --kind line` with replicated x: mean ± error per x over faint raw points; n<3 warnings.
