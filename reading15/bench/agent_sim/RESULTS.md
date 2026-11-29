# Agent 端到端模拟结果（本地近似 harness，不是平台成绩）

环境：`harness.py` 按题面复现运行约定：Skill 只读挂载，输入为 `/input/case.json` + `task.md`，预算 64 次请求 / 900 s / 单次 16384 token（含思考），容器断网，模型 deepseek-v4.1-flash（OpenAI 兼容端点）。3 个模拟案例由 `make_cases.py` 生成，语料是两篇 CC BY 4.0 开放获取论文的 JATS XML（Europe PMC：PMC13666207、PMC13665729），由 `jats2json.py` 转换：
- **sim-a**：按题面"输入修订"的形态构造：corpus-manifest.json + material.json（两篇汇总索引）+ primary-material.json + secondary-material.json（键名不同）+ secondary-publisher.xml（同一篇的其他格式）；任务是两篇论文的添加剂图谱，至少 3 个查询，跨篇合并与不得合并。
- **sim-b**：第一篇给 Markdown，第二篇给 JSON；任务是实体对齐（VOC / Voc / open-circuit voltage，以及两篇各自的对照器件）。
- **sim-c**：单篇 PDF（arXiv:1706.03762）；关系只允许"使用/属于/验证/对比"四类的三元组。

检查项（`check.py`）是我们自己从原文核对出来的：关键数值（23.9%、19.87%、400 h、1680 h、92.5%）、两篇都有节点、段落 ID 定位（不编页码）、推测性结论（may contribute）是否标为推测、至少 3 个查询、对照器件不合并、契约文件。不是平台白板。

## 第 1 轮：skill 初版与 base（2026-11-29，每种条件 2 次）
| 运行 | 结束原因 | 请求数 | 用时 | 检查 |
|---|---|---|---|---|
| sim-a base r1 | time_budget | 63 | 923 s | 2/10（没有写出 result.json） |
| sim-a base r2 | agent_done | 50 | 704 s | 10/10 |
| sim-b base r1 | request_budget | 64 | 860 s | 8/8 |
| sim-b base r2 | agent_done | 60 | 747 s | 8/8 |
| sim-c base r1 | agent_done | 48 | 713 s | 5/6（查询不足 3 个） |
| sim-c base r2 | request_budget | 64 | 854 s | 0/6（没有写出 result.json） |
| sim-a skill r1、r2 | **length_no_tools** | 8、9 | 112、118 s | 1/10、1/10 |
| sim-b skill r1 | agent_done | 50 | 573 s | 7/8 |
| sim-b skill r2 | **length_no_tools** | 8 | 147 s | 0/8 |
| sim-c skill r1、r2 | agent_done | 36、52 | 414、559 s | 6/6、6/6 |

**发现的问题**：初版 skill 有 3 次运行，agent 在读完两篇约 7 万字符后，试图在一次回复里构思整张图谱，**16384 token 全部耗在思考上**（约 5.7 万字符的 reasoning，正文为 0），回复被截断，任务就此结束。

**修复**（第 2 轮之前）：
1. 工作流改为**边读边写**：`read` 每部分缩小到约 12k 字符，每读一部分就写一个 `graph-<source>-<n>.json` 分片（各约 15 个实体和 15 条关系），最后单独写对齐和查询的分片；
2. 支持紧凑键名，证据可以写成 `"source/paragraph|quote"` 字符串；
3. 同一个实体 id 出现在多个分片时自动合并 mentions，关系 id 冲突时自动改名；
4. SKILL.md 明确规定不要一次构思整张图。

## 第 2 轮：修复后的 skill（同样的案例和预算，每个案例 2 次）
| 运行 | 结束原因 | 请求数 | 用时 | 检查 | 分片数 |
|---|---|---|---|---|---|
| sim-a skill r1 | agent_done | 45 | 392 s | 10/10 | 9 |
| sim-a skill r2 | agent_done | 37 | 368 s | 10/10 | — |
| sim-b skill r1 | agent_done | 29 | 301 s | 8/8 | — |
| sim-b skill r2 | agent_done | 31 | 317 s | 8/8 | — |
| sim-c skill r1 | agent_done | 21 | 208 s | 6/6 | — |
| sim-c skill r2 | agent_done | 33 | 294 s | 6/6 | — |

（sim-c 两次的 status 都是 partial，是 agent 自己做出的诚实判断：模拟用的 task.md 带有题面里"提供两篇论文"的修订说明，而 sim-c 只给了一个 PDF，所以跨篇部分无法完成。）

## 对照汇总（base 取第 1 轮，skill 取第 2 轮；base 不加载 Skill，不受 Skill 修改的影响）
| 案例 | base 检查 | skill 检查 | base 平均请求 | skill 平均请求 | base 平均用时 | skill 平均用时 |
|---|---|---|---|---|---|---|
| sim-a 两篇 JSON 语料 | 12/20 | **20/20** | 56.5 | 41.0 | 813 s | 380 s |
| sim-b 别名对齐 | 16/16 | 16/16 | 62.0 | 30.0 | 803 s | 309 s |
| sim-c PDF 三元组 | 5/12 | **12/12** | 56.0 | 27.0 | 783 s | 251 s |
| 合计 | 33/48 | **48/48** | 58.2 | 32.7 | 800 s | 313 s |

base 的 6 次里有 3 次触到预算上限（2 次用满 64 次请求，1 次超过 900 s），其中 2 次没有写出 result.json；skill 的 6 次都没有触到预算上限。
