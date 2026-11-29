# Agent 端到端模拟结果（本地近似 harness，不是平台成绩）

环境：`harness.py` 按题面复现运行约定：Skill 只读挂载在 `/skills/weekly-skill`（base 条件不挂载），输入为 `/input/case.json` + `task.md`，预算 64 次请求 / 900 s / 单次 16384 token（含思考），容器断网，模型 deepseek-v4.1-flash（OpenAI 兼容端点），每种条件 2 次。3 个模拟案例由 `make_cases.py` 生成：
- **sim-a**：单个 PDF（arXiv:1706.03762）；把摘要和结论拆成原子断言，绑定页码 + 段落位置，导出 TriG 和 CSV。
- **sim-b**：同一篇论文的 JSON（组织方段落 ID）+ JATS XML（PMC13666207，CC BY 4.0）；拆分第 2.4 节与第 5 节的器件参数、对照组数值和稳定性结果，区分直接结果与推测性解释，导出 JSON-LD。
- **sim-c**：单个 PDF（arXiv:1512.03385）；核验 case.json 中给定的 9 条断言（supported / partially_supported / contradicted / not_found），给出证据位置和理由。

检查项（`check.py`）是我们自己对照原文写的，不是平台白板：断言数量与原子性、关键数值分开成断言（如 28.4 与 41.8 BLEU）、条件保留（训练时长、single model 等）、结论覆盖、引文逐字率 ≥ 90%（按原文逐条核对）、页码 + 段落定位、来源元数据（arXiv 号 + 年份）、RDF 能解析（rdflib）、契约文件、校验结论是否正确。

## 试跑（2026-11-29 05:46，skill 每个案例 1 次）
| 运行 | 请求数 | 用时 | 检查 |
|---|---|---|---|
| sim-a skill | 55 | 473 s | 11/11 |
| sim-b skill | 28 | 283 s | 11/11 |
| sim-c skill | 31 | 232 s | 12/12 |

sim-a 用了 55 次请求，离 64 次上限太近。之后对 `nanopub.py` 和 SKILL.md 做了最后一轮修改（读一部分就写一个断言文件，目标 10–20 轮），下表是修改后的正式对照。

## 正式对照（2026-11-29 06:41，同一批案例与预算，每种条件 2 次）
| 运行 | 结束原因 | 请求数 | 用时 | 检查 | 引文逐字率 |
|---|---|---|---|---|---|
| sim-a base r1 | **time_budget** | 63 | 905 s | 1/11（没有写出 result.json） | — |
| sim-a base r2 | agent_done | 45 | 625 s | 9/11 | 62% |
| sim-a skill r1 | agent_done | 34 | 285 s | 11/11 | 100%（90 条） |
| sim-a skill r2 | agent_done | 22 | 208 s | 11/11 | 100%（62 条） |
| sim-b base r1 | **request_budget** | 64 | 795 s | 10/11（原子性不足） | 100% |
| sim-b base r2 | agent_done | 43 | 590 s | 11/11 | 100% |
| sim-b skill r1 | agent_done | 30 | 283 s | 11/11 | 100%（114 条） |
| sim-b skill r2 | agent_done | 31 | 301 s | 11/11 | 100%（128 条） |
| sim-c base r1 | agent_done | 63 | 702 s | 11/12 | 67% |
| sim-c base r2 | **request_budget** | 64 | 562 s | 11/12 | 76% |
| sim-c skill r1 | agent_done | 27 | 231 s | 12/12 | 100%（86 条） |
| sim-c skill r2 | agent_done | 34 | 267 s | 12/12 | 100%（36 条） |

## 汇总
| 案例 | base 检查 | skill 检查 | base 平均请求 | skill 平均请求 | base 平均用时 | skill 平均用时 |
|---|---|---|---|---|---|---|
| sim-a PDF 断言拆分 | 10/22 | **22/22** | 54.0 | 28.0 | 765 s | 246 s |
| sim-b JSON+XML 断言拆分 | 21/22 | **22/22** | 53.5 | 30.5 | 692 s | 292 s |
| sim-c 断言校验 | 22/24 | **24/24** | 63.5 | 30.5 | 632 s | 249 s |
| 合计 | 53/68 | **68/68** | 57.0 | 29.7 | 696 s | 262 s |

- base 的 6 次里有 3 次触到预算上限（1 次超时没有写出 result.json，2 次用满 64 次请求）；skill 的 6 次都在约一半的请求数内正常结束。
- base 的主要失分是**引文不逐字**（sim-a 62%，sim-c 67–76%：改写或拼接了原文）和**缺少页码 + 段落定位**；skill 的引文由脚本逐条对照原文，不一致时用原文替换并记录，所以每次都是 100%。
- 用时减少约 62%，请求数减少约 48%。

## 局限
- 模拟案例、任务描述和检查项是我们自己构造的，平台的 3 个正式案例和白板不公开；结果只说明在相近形态的任务上的差异。
- 每种条件只跑了 2 次，模型输出有随机性；表中数字是实际运行记录（`runs/<tag>/report.txt`），没有挑选。

## 复现
```bash
docker build -t reading01-sim -f Dockerfile.txt .
python3 make_cases.py PDF_DIR JATS_XML TASK_MD        # 生成 cases/
export DEEPSEEK_API_KEY=... DEEPSEEK_BASE_URL=...      # OpenAI 兼容端点
RDFPY=/path/to/python-with-rdflib ./run_matrix.sh deepseek-v4.1-flash 2 6 skill base
```
