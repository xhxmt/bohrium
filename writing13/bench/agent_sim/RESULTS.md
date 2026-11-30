# Agent 端到端模拟结果（本地近似 harness，不是平台成绩）

环境：`harness.py` 按题面复现运行约定：Skill 只读挂载在 `/skills/weekly-skill`（base 不挂载），输入为 `/input/case.json` + `task.md`，预算 64 次请求 / 900 s / 单次 16384 token（含思考），容器断网，模型 deepseek-v4.1-flash（OpenAI 兼容端点），每种条件 2 次。容器镜像见 `Dockerfile.txt`（Debian TeX Live：pdflatex、xelatex、latexmk、bibtex、biber、ctex、中文字体）。

3 个模拟工程由 `make_cases.py` 生成（为测试编写的合成工程）：
- **sim-a**：pdflatex + BibTeX 工程无法编译：宏包名拼错（amsmth、hyperef）、子文件中拼错的命令 `\texbf`、`\label` 在 `\caption` 前、表格一行多一个单元格、引用不存在的图、引用 .bib 中没有的文献。
- **sim-b**：把 article 草稿迁移到本地学位论文模板 `thesis.cls`（基于 ctexrep，XeLaTeX）：必填项（导师、学院、关键词）、`cnabstract` 环境、`\chapter`、biblatex + biber。
- **sim-c**：eqnarray 改 align、`$$` 改 `\[ \]`、`\eqref`、重复标签、10 列宽表不得缩放且不得有超宽盒子、保留全部数值。

检查项（`check.py`）在宿主机上把交付的工程**复制到新目录、用 latexmk 重新编译**后判定：编译无错误、无未定义/重复引用、无超宽盒子 > 1pt，以及内容与修复要求（宏包名改正而非删除、文本与数值保留、`\label` 位置、表格列数、不编造缺失的文献和图、模板类原样使用、必填项、章节层级、biblatex、align/eqref、不缩放表格、修改说明）。不是平台白板。

## 结果（2026-11-29，每种条件 2 次）
| 运行 | 结束原因 | 请求数 | 用时 | 检查 | 未通过 |
|---|---|---|---|---|---|
| sim-a base r1 | agent_done | 51 | 524 s | 11/11 | |
| sim-a base r2 | **request_budget** | 64 | 647 s | 11/11 | |
| sim-a skill r1、r2 | agent_done | 19、18 | 185、130 s | 11/11、11/11 | |
| sim-b base r1、r2 | **request_budget** | 64、64 | 700、682 s | 8/9、8/9 | 都没有把 `\section` 改成模板要求的 `\chapter` |
| sim-b skill r1、r2 | agent_done | 30、38 | 252、351 s | 9/9、9/9 | |
| sim-c base r1、r2 | agent_done | 48、57 | 502、627 s | 8/10、8/10 | 都保留了 `$$`/eqnarray，并用 `\resizebox` 缩放表格 |
| sim-c skill r1、r2 | agent_done | 42、42 | 432、475 s | 9/10、9/10 | result.json 的 `changes` 字段被 agent 用 `fields` 改成了一个文件名（修改本身已在 changes.diff 中） |

（检查脚本最初把 `%` 注释里的 `&` 也算进了表格列数，sim-a 有两次运行被误判；修正检查脚本后对全部运行重新打分，上表是修正后的结果，base 与 skill 用同一个检查脚本。）

## 汇总
| 案例 | base 检查 | skill 检查 | base 平均请求 | skill 平均请求 | base 平均用时 | skill 平均用时 |
|---|---|---|---|---|---|---|
| sim-a 修复编译 | 22/22 | 22/22 | 57.5 | 18.5 | 586 s | 157 s |
| sim-b 模板迁移（中文） | 16/18 | **18/18** | 64.0 | 34.0 | 691 s | 301 s |
| sim-c 公式与宽表 | 16/20 | **18/20** | 52.5 | 42.0 | 564 s | 454 s |
| 合计 | 54/60 | **58/60** | 58.0 | 31.5 | 614 s | 304 s |

- 质量：base 能把工程编译通过，但会用"能编过"的方式掩盖问题（`\resizebox` 缩放宽表、保留 `$$`/eqnarray），模板迁移时漏掉章节层级；skill 的 lint 把这些列为必须处理的项。
- 效率：请求数减少约 46%，用时减少约 50%；base 的 6 次中有 3 次用满 64 次请求。skill 一次 build 列出全部错误，并定位到子文件行号、给出 did-you-mean，所以 sim-a 只用了约 18 次请求。
- 运行后根据 sim-c 的结果在 SKILL.md 中补充：`fields` 不要把已映射的字段替换成文件名。这次修改之后没有再跑模拟。

## v1.1（2026-11-30，base 与 skill 同一代码版本、同一检查脚本，每种条件 2 次）

批次 `runs/1130-0729-deepseek-v4.1-flash`（base 与 skill）与 `runs/1130-0755-deepseek-v4.1-flash`（SKILL.md 加入宽表格做法后 sim-c skill 重跑）。

| 运行 | 结束原因 | 请求数 | 用时 | 检查 | 未通过 |
|---|---|---|---|---|---|
| sim-a base r1 | **time_budget** | 60 | 902 s | 11/11 | |
| sim-a base r2 | **request_budget** | 64 | 708 s | 10/11 | 仍有未定义引用/文献 |
| sim-a skill r1、r2 | agent_done | 25、25 | 202、202 s | 11/11、11/11 | |
| sim-b base r1 | **request_budget** | 64 | 695 s | 8/9 | 章节层级未改为 \chapter |
| sim-b base r2 | **request_budget** | 64 | 692 s | 9/9 | |
| sim-b skill r1、r2 | agent_done | 25、26 | 191、222 s | 9/9、9/9 | |
| sim-c base r1 | **request_budget** | 64 | 825 s | 8/10 | 仍有 eqnarray / `$$`；表格用了缩放 |
| sim-c base r2 | **request_budget** | 64 | 748 s | 0/2 | 没有交出 result.json 和工程 |
| sim-c skill r1、r2（首轮） | agent_done、request_budget | 36、64 | 409、591 s | 10/10、10/10 | （r2 用约 30 次调用自写脚本测量表格宽度） |
| sim-c skill r1、r2（SKILL.md 补充宽表格做法后） | agent_done | 23、31 | 246、273 s | 10/10、10/10 | |

汇总（sim-c skill 取重跑）：base 46/52（sim-c r2 无结果，只记 2 项），平均 63.3 次请求、762 s，6 次全部用满预算；skill 60/60，平均 25.8 次请求、223 s。

## 局限
- 工程、任务和检查项是我们自己构造的，平台正式案例和白板不公开；每种条件只跑了 2 次。
- 模拟镜像的 TeX Live 版本与正式环境可能不同（正式环境声明了 latex-compiler，具体发行版未公开）。

## 复现
```bash
docker build -t writing13-sim -f Dockerfile.txt .
python3 make_cases.py TASK_MD
export DEEPSEEK_API_KEY=... DEEPSEEK_BASE_URL=...
./run_matrix.sh deepseek-v4.1-flash 2 6 skill base       # 使用 SIM_IMAGE=writing13-sim:latest
python3 check.py runs/<tag>                               # 需要宿主机上有 latexmk
```
