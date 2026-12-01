# Agent 端到端模拟结果（本地近似 harness，不是平台成绩）

环境：`harness.py` 按题面复现运行约定：Skill 只读挂载在 `/skills/weekly-skill`（base 不挂载），输入为 `/input/case.json` + `task.md`，预算 64 次请求 / 900 s / 单次 16384 token（含思考），容器断网，模型 deepseek-v4.1-flash（OpenAI 兼容端点），每种条件 2 次。容器内没有 LibreOffice 和 LaTeX（正式环境声明了 office-renderer 与 latex-compiler）。

3 个模拟案例由 `make_cases.py` 生成。文献库是 21 条真实论文的元数据（BibTeX + RIS + CNKI 导出，含预印本/正式版、中英文题名、会议原版/期刊转载版、同名作者同年的另一篇），摘要是为测试写的转述；稿件是为测试写的：
- **sim-a**（Markdown，英文）：顺序编码制改 GB/T 7714-2015，编号乱序、悬空引用 [11]、文献库里没有的条目 [8]、段末堆引用、5 句缺来源的论断、2 处不支持句子的引用、文献表年份与文献库不一致。
- **sim-b**（Word，中文，上标引用）：删除一节（连同其引用）、移动一节并调整章节序号、为缺来源的 U-Net 句子补引用、上标顺序编码制重编号、中文专著条目。
- **sim-c**（Markdown，英文）：顺序编码制改 APA 7 著者-出版年制，用正式版替代预印本，检查每条引用是否支持句子（Batch Normalization 被错误地说成用于循环语言模型）。

检查项（`check.py`）是我们自己写的，不是平台白板：编号按首次出现且与文献表同步、目标格式、无重复条目、悬空引用的处理、编造条目不进文献表、缺来源论断补上正确文献、去掉不支持的引用、以文献库元数据为准、句子级引用映射、docx 章节删除/移动/序号/上标、APA 正文标注与列表排序、作者格式、DOI 形式、2016a/2016b 区分等。

## v1.1（2026-11-30，base 与 skill 同一批次、同一检查脚本，每种条件 2 次，批次 runs/1130-0741-deepseek-v4.1-flash）

| 运行 | 结束原因 | 请求数 | 用时 | 检查 | 未通过 |
|---|---|---|---|---|---|
| sim-a base r1 | agent_done | 44 | 564 s | 10/11 | GB/T 文献表缺 [J]/[C] 类型码、姓未大写 |
| sim-a base r2 | agent_done | 54 | 768 s | 10/11 | 悬空引用 [11]（Jiao survey） |
| sim-a skill r1、r2 | agent_done | 26、19 | 259、209 s | 11/11、11/11 | |
| sim-b base r1 | **request_budget** | 64 | 907 s | 10/10 | |
| sim-b base r2 | agent_done | 45 | 606 s | 10/10 | |
| sim-b skill r1、r2 | agent_done | 21、24 | 155、201 s | 10/10、10/10 | |
| sim-c base r1 | agent_done | 54 | 604 s | 10/11 | 正文仍有数字引用（应为著者-出版年） |
| sim-c base r2 | **request_budget** | 64 | 791 s | 2/11 | 没有交出改写稿与 APA 文献表 |
| sim-c skill r1、r2 | agent_done | 38、27 | 325、281 s | 11/11、11/11 | |

合计：base 52/64，平均 54.2 次请求、707 s；skill 64/64，平均 25.8 次请求、238 s。

## 第 1 轮（2026-11-29，每种条件 2 次）
| 运行 | 结束原因 | 请求数 | 用时 | 检查 |
|---|---|---|---|---|
| sim-a base r1 | agent_done | 62 | 806 s | 5/11（编号、GB/T 格式、编造条目、补引用、删除不支持引用、元数据均未达成） |
| sim-a base r2 | **request_budget** | 64 | 761 s | 11/11 |
| sim-a skill r1、r2 | agent_done | 25、24 | 219、191 s | 11/11、11/11 |
| sim-b base r1、r2 | agent_done | 56、36 | 627、429 s | 10/10、10/10 |
| sim-b skill r1、r2 | agent_done | 27、28 | 222、234 s | 10/10、10/10 |
| sim-c base r1 | **request_budget** | 64 | 652 s | 11/11 |
| sim-c base r2 | agent_done | 62 | 781 s | 11/11 |
| sim-c skill r1、r2 | agent_done | 41、51 | 308、448 s | 10/11、10/11 |

**发现的问题（sim-c skill）**：两次都把 NIPS 2012 原版和 CACM 2017 转载版合并，而规范记录按"字段最全"选成了 2017 年的期刊版，正文变成 "(Krizhevsky et al., 2017)"，用 2017 年的文献支撑 2012 年的竞赛结果。另外 agent 自己写脚本把 APA 题名改成句首大写，说明格式器缺少这条 APA 规则。

**修复**（第 2 轮之前）：
1. 两个非预印本版本相差 2 年以上（原版与转载版）时，默认以最早的原始发表版为规范记录，转载版的刊名卷期不并入，也不报字段冲突；`merge` 可写 `{"ids": [...], "canonical": "..."}` 指定。
2. APA 题名自动转为句首大写（保留 BERT、ImageNet、U-Net 等缩写和专有名词），会议论文写出 Vol.。

## 第 2 轮：修复后重跑 sim-c skill（其余案例未受这两处修改影响，沿用第 1 轮）
| 运行 | 结束原因 | 请求数 | 用时 | 检查 |
|---|---|---|---|---|
| sim-c skill r1 | request_budget | 64 | 473 s | 11/11 |
| sim-c skill r2 | agent_done | 40 | 306 s | 11/11 |

r1 用满了请求数，但结果已经完整（11/11）：它在 build 之后又花了约 30 次调用自己做预览 PDF、检查 docx 内部结构、改 result.json 的展示。从这次轨迹中又发现两个问题并已修复：Markdown 稿件的 Word 副本里 APA 文献表被合并成一个段落（没有 [n] 前缀时按空行切分）；APA/IEEE 作者名中带连字符的名字丢了连字符（Ming-Wei 应为 M.-W.）。这两处修复之后没有再跑模拟。

## 对照汇总（base 取第 1 轮；skill：sim-a、sim-b 取第 1 轮，sim-c 取第 2 轮）
| 案例 | base 检查 | skill 检查 | base 平均请求 | skill 平均请求 | base 平均用时 | skill 平均用时 |
|---|---|---|---|---|---|---|
| sim-a GB/T 重编号与核对 | 16/22 | **22/22** | 63.0 | 24.5 | 784 s | 205 s |
| sim-b 中文 docx 章节与上标 | 20/20 | 20/20 | 46.0 | 27.5 | 528 s | 228 s |
| sim-c APA 著者-出版年 | 22/22 | 22/22 | 63.0 | 52.0 | 716 s | 389 s |
| 合计 | 58/64 | **64/64** | 57.3 | 34.7 | 676 s | 274 s |

- 质量：base 在 sim-b、sim-c 上也能做对；差距在 sim-a（编号、去重、补引用和删引用同时出现时）：base 的一次运行只拿到 5/11。skill 的 6 次运行全部通过。
- 效率：请求数减少约 40%，用时减少约 60%；base 的 6 次里有 2 次用满 64 次请求。
- 第 1 轮 skill 在 sim-c 失分，修复后重跑通过；表中如实列出两轮。

## 局限
- 模拟案例、任务描述和检查项是我们自己构造的，平台的 3 个正式案例和白板不公开。
- 每种条件只跑了 2 次；sim-c 的 skill 数字来自修复后的重跑。
- 容器没有 LibreOffice/LaTeX，docx 的 PDF 预览和 tex 编译没有在模拟中覆盖（本地 `bench/cite_selftest.py` 覆盖了 LaTeX 编译）。

## 复现
```bash
docker build -t reading01-sim -f Dockerfile.txt .
python3 make_cases.py TASK_MD                         # 生成 cases/
export DEEPSEEK_API_KEY=... DEEPSEEK_BASE_URL=...      # OpenAI 兼容端点
./run_matrix.sh deepseek-v4.1-flash 2 6 skill base
```


## v2（2026-11-29，根据评审意见修改后，skill 每个案例 2 次，同一检查脚本）

修改内容：契约字段类型转换不再写出 null（列表/对象按需转成 Markdown）；load 完整打印本案任务与契约字段，语言与格式只按 case.json 判断；字段映射按匹配程度打分；result.json 列出全部输出文件，并把"材料缺失 / 无法判断 / 运行失败"分开列出；PDF 生成 PNG 预览；**Markdown 转 Word 时标题后紧跟的段落丢失**的问题已修复（用 LibreOffice Writer 实际渲染检查），Word 中生成真正的表格和加粗；共用模块删去其他赛题遗留的代码（71 KB → 22 KB）。本题另修：ISSN 被当作 ISBN 导致同一期刊的不同论文被合并（严重）；GB/T 会议论文/析出文献丢 DOI；Vancouver 会议论文缺页码；APA 括号内多篇按字母排序；Markdown 表格中的引用随正文重编号；非数字年份不再报错；无参考文献标题时移动章节不再丢失文献表；docx 移动章节不再抽出表格内段落；报告中列出句子原文与全部输出。

| | 检查 | 平均请求 | 平均用时 |
|---|---|---|---|
| v2 skill | 64/64（sim-a 22/22、sim-b 20/20、sim-c 22/22） | 34.2 | 298 s |

## v1.2 (2026-12-01, skill only, deepseek-v4.1-flash, 2 reps)

Run 1201-0725: sim-a 22/22, sim-b 20/20, sim-c 21/22 = 63/64; requests 16.0 / 16.5 / 37.5, time 111 / 81 / 239 s. The miss: in one sim-c repetition the agent kept the CACM 2017 journal version of Krizhevsky et al. as canonical (task asks for the published version; both are published), so the author-date check for 2012 failed.
