# 统计分析与结果解读 Skill：`research-stats-evidence`

赛题：统计分析与结果解读（`challenge-c0e1e220`）。入口 [`SKILL.md`](SKILL.md)。

## 用途
对实验/数据库导出的科研表格回答“组间有没有差异、差多大、有多确定、能不能写进报告”。真实痛点：缺失值当 0、重复记录让 n 变大、三组套两样本 t 检验、不检验正态/方差齐、只报 p 不报效应量和置信区间、多重比较不校正、报告里手抄数字出错。

不处理：不做实验设计、样本量估算和论文写作；不替用户决定研究设计（配对/独立需由数据字典或题目给出，否则列为待确认）。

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
1) 读题与字典，记下设计结构；2) `inventory`+`profile` 定位缺失/异常/重复；3) 立即写 partial result.json；4) 必要时 `clean`（规则来自字典）；5) `compare`/`corr`/`regress`/`chisq`/`describe`/`sql`，每个问题一个 JSON；6) 每个主问题一张显示原始数据的图 + `chartcheck`；7) 报告用 `fill` 模板从 JSON 回填数字，再 `checknums` 校验；8) 合同完整 result.json。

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
