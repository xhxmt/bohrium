# 多步骤数据分析 Agent Skill：`multistep-research-data-pipeline`

赛题：多步骤数据分析 Agent（`agent-6aefb2fd`）。入口 [`SKILL.md`](SKILL.md)。

## 用途
把“一批原始表格 + 一句需求”推进成可交回的组会报告：导入与字段对齐、清洗、统计、出图、报告五段在同一环境串通，每一步都能定位、回滚和复跑。真实痛点：不知道读哪张表/哪一列、跨表主键对不齐、清洗掉多少行说不清、只剩结论和截图、失败后只能从头再来。

不处理：不做实验设计、不训练机器学习模型、不替用户决定未在字典或题目中说明的研究设计。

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
0) brief：读题与字典，写 plan.md（问题→表/字段/单位→命令），保存 partial result；1) import：`inventory`（含 SQLite schema、sha256）+ `profile` + 多源时 field_map.csv，键对齐用 SQL/profile 验证；2) clean：rules.json → `clean`（self_check）；3) analyse：每问题一个 JSON；4) visualise：`plot` + `chartcheck`；5) report：`fill` 回填 + `checknums`；6) deliver：合同完整 result.json。每步结束 `checkpoint` 写 pipeline_state.json（输入/输出 sha256、行数；声明 done 但输出缺失会自动记为 failed）。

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
