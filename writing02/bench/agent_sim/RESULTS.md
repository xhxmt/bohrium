# Agent 端到端模拟结果（本地近似 harness，不是平台成绩）

环境：`harness.py` 按题面复现运行约定：Skill 只读挂载在 `/skills/weekly-skill`（base 不挂载），输入为 `/input/case.json` + `task.md`，预算 64 次请求 / 900 s / 单次 16384 token（含思考），容器断网，模型 deepseek-v4.1-flash（OpenAI 兼容端点），每种条件 2 次。

3 个模拟案例由 `make_cases.py` 生成（为测试编写的合成文本）：
- **sim-a**（英文，Markdown + 术语表）：材料学摘要与引言，含主谓一致、冠词、不可数名词、中式英语套话、口语、术语表禁用形式（solid state electrolyte、data set）、缩写 SSE 定义两次；要求不改变限定词（may/could/suggest）、数字、单位、引用和图号。
- **sim-b**（中文，Word，上标引用）：基金申请书"立项依据"，含口语（我们觉得、非常快）、绝对化（国际首创、彻底解决）、半角标点、"进行+动词"；要求保留数据、"约""有望""尚无直接证据"和上标引用。
- **sim-c**（LaTeX）：改为美式拼写并修正主谓一致，公式、`\cite`、`\ref` 必须逐字不变，"might""only""correlated"不得改变强度。

检查项（`check.py`）是我们自己写的，不是平台白板：语法错误是否改掉、中式英语开头、限定词/否定/相关性是否保留、数字单位引用图号是否原样、术语表、缩写只定义一次、docx 能打开且上标保留、口语与绝对化是否去掉、全角标点、LaTeX 记号逐字不变、美式拼写、修改清单（含类型和理由）。

## 结果（2026-11-29，每种条件 2 次）
| 运行 | 结束原因 | 请求数 | 用时 | 检查 | 未通过 |
|---|---|---|---|---|---|
| sim-a base r1、r2 | agent_done | 46、46 | 566、504 s | 11/12、11/12 | 都保留了 "With the rapid development of … plays an important role" 式开头 |
| sim-a skill r1、r2 | agent_done | 23、35 | 213、321 s | 12/12、12/12 | |
| sim-b base r1、r2 | agent_done | 49、50 | 506、584 s | 9/9、9/9 | |
| sim-b skill r1、r2 | agent_done | 32、22 | 265、188 s | 9/9、9/9 | |
| sim-c base r1、r2 | agent_done | 54、41 | 715、593 s | 9/9、9/9 | |
| sim-c skill r1、r2 | agent_done | 35、47 | 269、347 s | 9/9、9/9 | |

## 汇总
| 案例 | base 检查 | skill 检查 | base 平均请求 | skill 平均请求 | base 平均用时 | skill 平均用时 |
|---|---|---|---|---|---|---|
| sim-a 英文摘要与引言 | 22/24 | **24/24** | 46.0 | 29.0 | 535 s | 267 s |
| sim-b 中文基金申请书（docx） | 18/18 | 18/18 | 49.5 | 27.0 | 545 s | 226 s |
| sim-c LaTeX 美式英语 | 18/18 | 18/18 | 47.5 | 41.0 | 654 s | 308 s |
| 合计 | 58/60 | **60/60** | 47.7 | 32.3 | 578 s | 267 s |

- 质量：这 3 个案例的错误类型比较明确，base 也基本能做对；差距在 sim-a 的中式英语开头（base 两次都没改）。skill 的主要增益是**可核验性**：每处修改都有类型、理由、逐词差异和守恒检查结果（数字、引用、限定词、否定、相关/因果），而 base 的修改清单格式不固定、没有这类核对。
- 效率：请求数减少约 32%，用时减少约 54%。
- 说明：检查脚本最初按"最大的 .md 文件"找润色稿，结果在 sim-a 的 skill 运行中取到了 edits-1.md，在 base 运行中取到了 base agent 自己写的 SKILL.md；改为优先取任务指定的文件名后，对全部运行重新打分，上表是重新打分后的结果。模拟运行期间修正了几条规则（图表编号同义归一的顺序、两词术语变体的识别、带连字符修饰语的主谓一致提示），部分运行用的是修正前的版本。

## 局限
- 案例、任务和检查项是我们自己构造的，平台正式案例和白板不公开；每种条件只跑了 2 次。
- 检查项只覆盖可以机械判定的方面；润色是否地道、是否更好读没有被打分。

## 复现
```bash
docker build -t reading01-sim -f Dockerfile.txt .
python3 make_cases.py TASK_MD
export DEEPSEEK_API_KEY=... DEEPSEEK_BASE_URL=...
./run_matrix.sh deepseek-v4.1-flash 2 6 skill base
```
