# Agent 端到端模拟结果（本地近似 harness，不是平台成绩）

环境：`harness.py` 按题面复现运行约定：Skill 只读挂载在 `/skills/weekly-skill`，输入为 `/input/case.json` + `task.md`；预算 64 次请求、900 s、单次 16384 token；容器断网，4 CPU。模型为 deepseek-flash（第 1–2 轮）和 deepseek-v4.1-flash（第 3 轮，OpenAI 兼容端点），镜像见 `Dockerfile.txt`。3 个模拟案例由 `make_cases.py` 用 arXiv 公开论文生成，三者的题型和契约字段名都不同：
- sim-a：Attention 论文，完整笔记，契约要求 `notes.md`；
- sim-b：LIGO GW150914 论文，一页纸笔记，要求"三条主要结果、两条局限、一条延伸"；
- sim-c：ResNet 论文，卡片加可检索知识点，契约要求 `notes.jsonl`。

检查项（`check.py`）是我们自己从原文核对出来的标准答案，比如关键数值、条目数量、章节覆盖、锚点数量，不是平台白板。

## 2026-11-29 第 1 轮（Skill 初版，3 次运行）
| 案例 | 检查 | 请求数 | 用时 |
|---|---|---|---|
| sim-a | 9/9 | 38 | 204 s |
| sim-b | 9/9 | 49 | 279 s |
| sim-c | 10/10 | 38 | 218 s |

trace 显示，请求主要浪费在 agent 阅读脚本源码，以及 build 之后的额外美化（自行渲染 PDF、写 README）。因此 SKILL.md 增加了三条规则：写明字段映射和数值规则、禁止读源码、build 没有 CHECK 就收尾。

## 2026-11-29 第 2 轮（当前版本）
| 运行 | 检查 | 请求数 | 用时 | 最终 build |
|---|---|---|---|---|
| sim-a skill r1 | 9/9 | 16 | 140 s | 205 个锚点全部核验，24 个章节笔记，0 个 CHECK |
| sim-a skill r2 | 9/9 | 21 | 162 s | 198 个锚点全部核验，发现 EN-FR BLEU 在正文（41.0）和表 2（41.8）之间不一致，记入 uncertainties |
| sim-b skill r1 | 9/9 | 28 | 186 s | 106 个锚点，数值 169/169 在锚点原文中找到 |
| sim-b skill r2 | 9/9 | 20 | 186 s | 121 个锚点，三条结果、两条局限、一条延伸，与要求一致 |

这一轮的 base 对照和 sim-c 因 API 账户余额不足（HTTP 402）中断，没有拿到有效数据；改用另一个端点后在第 3 轮补齐。

## 2026-11-29 第 3 轮：完整对照（deepseek-v4.1-flash，同一 Skill 版本，每种条件 2 次）
| 运行 | 结束原因 | 请求数 | 用时 | 首次写出 result.json | 检查 |
|---|---|---|---|---|---|
| sim-a base r1 | agent_done | 54 | 616 s | 428 s | 9/9 |
| sim-a base r2 | request_budget | 64 | 691 s | 437 s | 8/9（锚点 < 20） |
| sim-a skill r1 | agent_done | 23 | 207 s | 12 s | 9/9 |
| sim-a skill r2 | agent_done | 14 | 157 s | 12 s | 9/9 |
| sim-b base r1 | request_budget | 64 | 903 s | 190 s | 8/9（结果条目没有定位） |
| sim-b base r2 | request_budget | 64 | 868 s | 612 s | 9/9 |
| sim-b skill r1 | agent_done | 29 | 275 s | 17 s | 9/9 |
| sim-b skill r2 | agent_done | 38 | 381 s | 13 s | 9/9 |
| sim-c base r1 | request_budget | 64 | 782 s | 652 s | 10/10 |
| sim-c base r2 | agent_done | 59 | 745 s | 533 s | 10/10 |
| sim-c skill r1 | agent_done | 34 | 344 s | 12 s | 10/10 |
| sim-c skill r2 | agent_done | 34 | 332 s | 11 s | 10/10 |

汇总：内容检查 base 54/56、skill 56/56；平均请求数 base 61.5、skill 28.7；平均用时 base 767 s、skill 283 s；用满请求预算的次数 base 4/6、skill 0/6。
