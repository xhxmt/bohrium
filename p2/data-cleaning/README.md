# 科研数据清洗与处理 Skill：`research-table-cleaning-audit`

赛题：科研数据清洗与处理（`challenge-a0e888fa`）。入口 [`SKILL.md`](SKILL.md)。

## 用途
把科研表格（含从已发表文献转录、带存储/编码故障的汇总表）按数据字典、逐指标单位/QC 规则和清洗工单清洗成可直接统计的表，并交付能逐字段复核的质量报告。真实痛点：缺失码（空白、-999、ND、<LOD、NR）被当成 0 或均值填补；同一样品因大小写/空格变体重复出现；mg/dL 与 µg/L 混排；文件经 Windows 工具导出后 µ 变成 Î¼；质量报告里的数字与清洗后的表对不上。

不处理：不做统计建模与假设检验、不做缺失值插补（除非工单明确给出替代值）、不推断总体统计量、不做数据库运维。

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
1) 读完字典/QC 规则/工单，把工单拆成 W1..Wn；2) `inventory` + `profile` 一次给出每字段缺失类 token、哨兵值、删失值、非数值、行内单位、大小写变体、乱码单元格、键重复组；3) 立即写 partial 的 result.json；4) 由字典生成 `rules.json`（每条规则带 source 出处）；5) `clean` 产出 cleaned.csv（含 source_row 回指）、flags.csv、changes.csv（原值→新值）、duplicates.json、raw_snapshot（字节拷贝+sha256）、quality_report.json/.md（报告数字由脚本从输出文件重新计数自检）；6) 清洗后再 profile，逐条核对工单；7) 报告数字用 `checknums` 校验；8) 合同完整的 result.json。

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
