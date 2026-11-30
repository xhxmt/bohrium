# Agent 端到端模拟结果（本地近似 harness，不是平台成绩）

环境：`harness.py` 按题面复现运行约定：Skill 只读挂载在 `/skills/weekly-skill`，输入为 `/input/case.json` + `task.md`，预算 64 次请求、900 s、单次 16384 token，容器断网，4 CPU。模型为 deepseek-v4.1-flash（OpenAI 兼容端点）。3 个模拟案例由 `make_cases.py` 生成：
- sim-a：arXiv:1706.03762 的摘要与第 1–3 节，英译中，任务中给定术语表；
- sim-b：合成的中文电解质论文全文，中译英，契约字段为 translated_title / aligned_segments / terminology / verification / untranslated；
- sim-c：arXiv:1512.03385 的摘要与第 1–3 节，约 1.7 万字符，长文分段翻译，契约要求 `translation_zh.md`。

检查项（`check.py`）是我们自己从原文核对出来的：引用标记、数字、术语、否定、标题与题注、段落定位。只有在中文上下文中出现的引用标记和数字才算已翻译（同一行前面有汉字），双语文件里回显的原文不算。这些不是平台白板。

## 2026-11-30：v1.1，skill 与 base 同一批次（每种条件 2 次，批次 runs/1130-0736-deepseek-v4.1-flash）

| 运行 | 结束原因 | 请求数 | 用时 | 检查 | 未通过 |
|---|---|---|---|---|---|
| sim-a base r1、r2 | agent_done | 59、57 | 765、847 s | 10/10、9/10 | r2：段落定位少于 30 处 |
| sim-a skill r1、r2 | agent_done | 43、22 | 406、198 s | 10/10、10/10 | |
| sim-b base r1、r2 | agent_done | 44、41 | 712、530 s | 8/9、8/9 | 段落定位少于 12 处 |
| sim-b skill r1、r2 | agent_done | 19、17 | 161、120 s | 9/9、9/9 | |
| sim-c base r1、r2 | agent_done | 54、46 | 793、665 s | 8/9、8/9 | 段落定位少于 40 处 |
| sim-c skill r1、r2 | agent_done | 25、21 | 257、228 s | 9/9、9/9 | |

合计：base 51/56，平均 50.2 次请求、719 s；skill 56/56，平均 24.5 次请求、228 s。skill 译文中 60 × 10^4、脚注号 `[^n]`、表 1 的表头与行名均正确保留或翻译。

## 2026-11-29：skill 与 base 对照（每种条件 2 次）
| 运行 | 结束原因 | 请求数 | 用时 | 检查 |
|---|---|---|---|---|
| sim-a base r1 | agent_done | 54 | 624 s | 9/10（缺段落定位） |
| sim-a base r2 | agent_done | 55 | 616 s | 9/10（缺段落定位） |
| sim-a skill r1 | agent_done | 24 | 200 s | 10/10 |
| sim-a skill r2 | agent_done | 32 | 269 s | 10/10 |
| sim-b base r1 | request_budget | 64 | 705 s | 8/9（缺段落定位） |
| sim-b base r2 | agent_done | 55 | 693 s | 8/9（缺段落定位） |
| sim-b skill r1 | agent_done | 24 | 175 s | 9/9 |
| sim-b skill r2 | agent_done | 35 | 259 s | 9/9 |
| sim-c base r1 | agent_done | 56 | 672 s | 8/9（缺段落定位） |
| sim-c base r2 | agent_done | 60 | 633 s | 8/9（缺段落定位） |
| sim-c skill r1 | agent_done | 32 | 239 s | 9/9 |
| sim-c skill r2 | agent_done | 22 | 186 s | 9/9 |

汇总：内容检查 base 50/56、skill 56/56；平均请求数 base 57.3、skill 28.2；平均用时 base 657 s、skill 221 s；用满请求预算的次数 base 1/6、skill 0/6。

skill 6 次运行的最终 build（来自 `qa_report.json`）：
| 运行 | 段落覆盖 | 术语（全文一致） | 遗留 CHECK | REVIEW | 批次数 | 中途 save 报 CHECK 后修正的次数 |
|---|---|---|---|---|---|---|
| sim-a r1 | 57/57 | 38（38） | 0 | 0 | 4 | 1 |
| sim-a r2 | 57/57 | 28（28） | 0 | 2 | 4 | 1 |
| sim-b r1 | 20/20 | 33（33） | 0 | 3 | 2 | 1 |
| sim-b r2 | 20/20 | 27（27） | 0 | 3 | 3 | 1 |
| sim-c r1 | 56/56 | 37（37） | 0 | 1 | 5 | 1 |
| sim-c r2 | 56/56 | 29（29） | 0 | 1 | 4 | 3 |

说明：
- base 在数字、引用、术语和否定这些内容项上也大多能通过；它的差距在于**没有段落级定位**（输出是整块译文，无法逐段指回原文），以及效率（请求数约为 skill 的 2 倍，用时约为 3 倍）。
- 检查脚本的两个正则（"3.3. 网络架构"、"图 2."，原文带句点）最初写得过严，修正后重新给 base 和 skill 一起打分，上表是修正后的结果。
