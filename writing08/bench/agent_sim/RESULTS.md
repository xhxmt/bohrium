# Agent 端到端模拟结果（本地近似 harness，不是平台成绩）

环境：`harness.py` 按题面复现运行约定：Skill 只读挂载在 `/skills/weekly-skill`（base 不挂载），输入为 `/input/case.json` + `task.md`，预算 64 次请求 / 900 s / 单次 16384 token（含思考），容器断网，模型 deepseek-v4.1-flash（OpenAI 兼容端点），每种条件 2 次。

3 个模拟案例由 `make_cases.py` 生成。文献元数据来自真实论文，摘要/发现/局限是为测试写的简短转述，"本文"材料是合成的：
- **sim-a**（英文）：6 篇长序列注意力论文的 .bib（其中 Performer 只有题名），本文方法说明与结果表；写完整引言（背景、相关工作、研究空白、贡献），IEEE。
- **sim-b**（中文）：4 篇钙钛矿钝化论文的 JSON 列表（含 findings / limitations 字段），本文要点；写中文引言，GB/T 7714 顺序编码制。
- **sim-c**（英文）：重写一份逐篇罗列的相关工作草稿，草稿中有错误转述（Reformer 被说成低秩投影）、错误数字（BigBird "16 times"）和文献库之外的引用（smith2021sparse）。

检查项（`check.py`）是我们自己写的，不是平台白板：四个部分、只引用文献库中的文献且交付参考文献表、正文无材料之外的数字、贡献使用本文结果并说明适用范围、空白由已引工作的局限推出、相关工作分组比较而非逐篇罗列、无空话式背景、对只有题名的文献不做无依据的转述、证据映射，以及（sim-c）删除库外引用、改正错误转述与数字、报告修改。

## 结果：v3（2026-11-30，base 与 skill 同一批次、同一检查脚本，每种条件 2 次）

`check.py` 自 v2 起未再修改；本表所有运行用同一份代码（v3）、同一模型和同一批次，原始日志 `runs/1130-0526-deepseek-v4.1-flash/report.txt`。

| 运行 | 结束原因 | 请求数 | 用时 | 检查 | 未通过 |
|---|---|---|---|---|---|
| sim-a base r1 | **request_budget** | 64 | 723 s | 8/11 | 参考文献表不可用；正文有材料之外的数字；相关工作逐篇罗列 |
| sim-a base r2 | agent_done | 47 | 697 s | 10/11 | 参考文献表不可用 |
| sim-a skill r1、r2 | agent_done | 22、36 | 207、339 s | 11/11、11/11 | |
| sim-b base r1 | agent_done | 44 | 547 s | 9/10 | 正文有材料之外的数字 |
| sim-b base r2 | agent_done | 64 | 814 s | 9/10 | 正文有材料之外的数字 |
| sim-b skill r1、r2 | agent_done | 21、30 | 226、289 s | 10/10、10/10 | |
| sim-c base r1 | agent_done | 40 | 550 s | 8/10 | 仍逐篇罗列；参考文献表不可用 |
| sim-c base r2 | agent_done | 49 | 601 s | 9/10 | 参考文献表不可用 |
| sim-c skill r1、r2 | agent_done | 36、22 | 324、195 s | 10/10、10/10 | |

| | base | skill |
|---|---|---|
| 检查通过 | 53/62 | **62/62** |
| 平均请求数 | 51.3（2 次用满 64） | **27.8** |
| 平均用时 | 655 s | **263 s** |
| 首次写出 result.json | 495 s | **15 s**（load 时先写占位，build 覆盖） |
| 平均输入 token | 2.83 M | **0.91 M** |

- base 的失败集中在三类：**参考文献表不可用**（未生成、含库外文献或留着原始标记，4 次）、**正文出现材料之外的数字**（自行换算的百分比、差值，3 次）、**逐篇罗列**（2 次）。skill 的引用和文献表由脚本按目标格式生成，数字逐个核对来源，6 次全部通过。
- v3 产出另有 `introduction.pdf` 与 `_preview-*.png` 渲染预览（6/6），result.json 无空字段（6/6）；sim-a 中只有题名的 Performer 两次都没有被转述或归入某条技术路线（未在正文引用）。

## 历史
- v1（11-29）：base 54/62，skill 61/62（当时 check.py 把文献表后的说明行当成条目，修正后重新打分）。
- v2（11-29）：skill 62/62，未重跑 base；"分组比较"判定改为"有段落同时引用两篇以上文献"后，v1 的 base 重新打分为 56/62。
- v3（11-30）：上表，base 与 skill 同批重跑。

## 局限
- 案例、任务和检查项是我们自己构造的，平台正式案例和白板不公开；每种条件只跑了 2 次，同一版本不同批次的请求数可相差 10 次以上，数字只说明量级和方向。
- 3 个案例的文献都是 JSON / BibTeX 中的摘要或转述，没有真实 PDF 全文；PDF 读取只在自测中覆盖。
- 论断与证据在语义上是否一致只做了针对性检查（错误转述、数字），没有逐句人工评审。

## 复现
```bash
docker build -t writing08-sim -f Dockerfile.txt .
python3 make_cases.py TASK_MD
export DEEPSEEK_API_KEY=... DEEPSEEK_BASE_URL=...
./run_matrix.sh deepseek-v4.1-flash 2 6 skill base
```

## v4 (2026-12-01, skill only, deepseek-v4.1-flash, 2 reps)

Run 1201-0724: sim-a 22/22, sim-b 19/20, sim-c 20/20 = 61/62; requests 26.5 / 24.0 / 34.5, time 182 / 171 / 228 s. Output of sim-a grows from ~850 to 1355-1699 words with 6 references (title-only Performer cited as see-also) and an in-text comparison table (Table 1). The one miss (sim-b r1 evidence map) was a pointer string in plan.json `fields` overriding the build's contract field; fixed in introkit 1.3 (build content is kept, the pointer goes to `field_notes`). check.py: `section()` now includes sub-headings (### 2.1 ...) under Related Work, which had made a grouped related work look ungrouped.
