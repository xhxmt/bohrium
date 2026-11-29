# 质量判据（build 实际执行的规则）

所有规则都在 `scripts/nanopub.py build` 中实现，结果写入 `nanopub/quality.json` 与 `report.md`。`CHECK` 表示必须修正（status 会是 partial），`REVIEW` 表示需要人工确认，`FIXED` 表示脚本已自动修正并记录。

## 1. 断言粒度（拆得细）

| 判据 | 级别 |
|---|---|
| 陈述中含 `;` / `；` | CHECK：不是原子断言 |
| 含 `respectively` / `分别` | CHECK：一句装了多个数值 |
| 去掉主体/客体名称里的数字后，仍有 ≥ 4 个不同的数值 | CHECK |
| 超过 45 个词 | CHECK |
| `and / while / whereas / but / although / 并且 / 而且` 连接的两半各自都有谓语动词 | REVIEW：可能是两条断言 |
| 两条断言的词集合 Jaccard 相似度 > 0.85 | REVIEW：近似重复 |
| 主体、谓词、客体、数值、条件规范化后完全相同 | FIXED：合并，证据并入第一条，记录在 `merged_duplicates` |

同一原句拆出的断言用 `group` 关联，便于回到原句。

## 2. 最小充分证据（对得上）

1. **定位**：按 `source/paragraph` 找段落。段落 ID 写错但引文能在别处逐字找到时，自动改到正确的段落（FIXED）；完全找不到时报 CHECK。
2. **逐字**：引文先按原样匹配，再忽略大小写、空白、标点和上下标匹配；匹配成功后，`quote` 取原文中的那一段字符串。不能匹配时用脚本选出的原文片段替换，你的引文保存在 `quote_agent` 中（FIXED）。
3. **充分**：断言的数值（`value` 和陈述中的数字，不含名称和条件里的数字）必须出现在证据片段中。缺少时，把片段扩到包含该数值的最短句子窗口（最多 3 句，FIXED）；条件里的数字只会把片段扩到它所在的整句。数值在整个证据段落中都找不到时报 CHECK。
4. **最小**：片段超过 70 个词，且同时满足数值和名称要求的最小句子窗口不到原片段的 70% 时，裁成该窗口（FIXED）。
5. **没给引文时**：选同时包含断言数值和主体/客体名称的最短句子窗口。
6. **位置**：每条证据记录段落 ID、页码（只有 PDF 才有）、章节、句子序号、字符偏移、前后各 40 字符；表格行证据另外记录表头。

## 3. 主体与关系（主体、方向）

| 判据 | 级别 |
|---|---|
| 主体和客体都不出现在证据段落中 | REVIEW：可能是主体混淆或段落引错 |
| 主体不出现（证据用代词，例如 "our model"） | REVIEW；表格行证据不报，记 flag `subject_implicit` |
| 比较类谓词（outperforms / underperforms / comparable_to / compared_with）的比较对象不在证据中 | REVIEW |
| 谓词不在词表中 | REVIEW：保留为自定义 `cv:` 术语 |
| 一条断言的证据来自两篇论文，且没有 `cross_paper` 标记 | CHECK |

## 4. 证据类型与极性

| 判据 | 处理 |
|---|---|
| 证据片段中有推测词（may, might, could, suggest, indicate, likely, hypothesize, appear to, 可能, 推测…），而证据类型写的是 direct / method / indirect | FIXED：改为 `hypothesis`，原值保存在 `evidence_type_agent` |
| 推测词不在片段中、但在片段所在的句子中 | REVIEW（flag `hedged_context`） |
| 片段中有引用标记（[12]、(Smith et al., 2019)、previously reported）而证据类型是 direct | REVIEW：如果是转述他人工作，应为 `cited` |
| 证据是否定的（not, no, without, failed to, no significant, 未, 没有…），而断言不是；或者反过来 | REVIEW（flag `polarity_mismatch`） |

## 5. 置信度（可复现）

| 置信度 | 条件 |
|---|---|
| `none` | 没有可定位的证据 |
| `low` | 证据类型为 hypothesis；或数值不在证据中；或主体和客体都不在证据中；或极性不一致 |
| `medium` | 证据类型为 indirect / cited / background；或有其他 flag；或证据片段是脚本选的 |
| `high` | 其余情况：你给的逐字证据（或经扩展/裁剪），数值都在证据中，证据类型为 direct / method / negative，没有 flag |

`confidence_basis` 把判定依据写成一行文字，例如 `verbatim evidence; numbers found in evidence; evidence type direct`。

## 6. 来源元数据（追得回）

- 只用材料里能找到的值，每个值记录出处（`metadata_evidence`）：材料文件的元数据、case.json、JATS `<pub-date>` / `<journal-title>` / `<article-id>`、PDF 首页文字层（DOI、arXiv 号、版本与日期、会议年份、©年份）、PDF 文档信息。
- arXiv 版本号与日期来自首页左侧的 arXiv 标记，它表示**这个版本**的日期，不是首次发表日期；只能从 arXiv 号推出的年份写成 `year_first_submitted`。
- 你通过 `source_metadata` 补充的值必须在给出的段落中逐字找到，否则报 CHECK。
- 缺失项写进 `metadata_not_reported`、`not_reported` 和 `uncertainties`，绝不猜测。

## 7. 覆盖

- `load` 列出候选断言句：有结论性提示词（we show、achieve、outperform、improve、significant、state-of-the-art、first、提高、优于…），或带数值和指标，在摘要/结果/结论章节中加分。作者贡献等脚注不算。
- `build` 报告候选句覆盖率和排名靠前的未覆盖句（UNCOVERED）。任务点名了段落时写 `target_paragraphs`，这些段落里的每一句都要有断言，或者列入 `non_claim_sentences`。

## 8. 序列化

TriG、N-Quads、JSON-LD 由同一组四元组生成。build 会用严格的行正则重新解析 N-Quads；安装了 rdflib 时也解析 TriG，出错时报 CHECK。开发时用 rdflib 7 验证过：三种格式解析出的四元组数量相同，命名图集合也一致（见 `bench/np_selftest.py`）。
