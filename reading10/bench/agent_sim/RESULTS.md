# Agent 端到端模拟结果（本地近似 harness，不是平台成绩）

环境：`harness.py` 按题面复现运行约定：Skill 只读挂载在 `/skills/weekly-skill`，输入为 `/input/case.json` + `task.md`；预算 64 次请求、900 s、单次 16384 token；容器断网，4 CPU。模型为 deepseek-flash，镜像见 `Dockerfile.txt`。3 个模拟案例由 `make_cases.py` 用 arXiv 公开论文生成，三者的题型和契约字段名都不同：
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

**未完成**：同一轮中的 base 对照（不加载 Skill）和 sim-c，因模拟所用的 API 账户余额不足（HTTP 402）中断，没有拿到有效数据，这里不报告 base 的数字。平台会在固定案例上自行做 base 与 Skill 的对照。
