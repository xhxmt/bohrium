# 字段字典（nanopub-claim-evidence）

## 1. 输入：Agent 写的断言文件 `/app/work/np/claims-<source>-<n>.json`

顶层：`{"assertions": [...], 可选的顶层键}`；也可以直接写一个断言数组。所有 `claims*.json` 会按文件名顺序合并，id 重复时自动改名（`A3` → `A3_2`）。

| 紧凑键 | 完整键 | 类型 | 必需 | 含义 |
|---|---|---|---|---|
| `id` | id | str | 建议 | 断言编号，例如 `A1`、`P1-3` |
| `st` | statement | str | 是 | 一句完整、可单独判真假的陈述，不用代词 |
| `s` | subject | str 或 {name, aliases, id} | 是 | 主体，用原文写法 |
| `p` | predicate | str | 是 | 谓词，取自 docs/VOCAB.md，同义词会自动映射 |
| `o` | object | str 或 {name, aliases, id} | 视谓词而定 | 客体；`has_value` 时为指标（例如 BLEU、PCE） |
| `v` | value | str | 有数值时 | 数值（可带比较符号：`> 2.0`、`over 95`） |
| `u` | unit | str | 否 | 单位（%、BLEU、mA cm−2、h） |
| `c` | conditions | list[str] 或 str（以 ; 分隔） | 有条件时 | 适用条件：数据集、样本、剂量、器件结构、时长… |
| `q` | qualifiers | list[str] | 否 | 限定范围（"single model"、"in ambient air"） |
| `k` | kind | str | 否 | result / comparison / method / dataset / definition / background / limitation / hypothesis / novelty / conclusion |
| `et` | evidence_type | str | 否（默认 direct） | direct / indirect / hypothesis / cited / negative / method / background |
| `e` | evidence | list | 是（not_found 除外） | `"S1/<段落ID>"` 或 `"S1/<段落ID>|<逐字短语>"`，或对象 `{source, paragraph, quote}` |
| `g` | group | str | 否 | 同一原句拆出的断言共用的组号 |
| `n` | note | str | 否 | 推理过程、判定理由 |
| `neg` | negated | bool | 否 | 断言本身是否定的 |
| `x` | cross_paper | bool | 否 | 明确的跨篇比较（允许引用两篇） |
| `given` | given_claim | str | 校验任务 | 待核验的原断言原文 |
| `vd` | verdict | str | 校验任务 | supported / partially_supported / not_supported / contradicted / not_found / cannot_determine |
| `cf` | confidence | str | 否 | 你的置信度；脚本会按判据重算，二者不同时你的值保存在 `confidence_agent` |

可选顶层键：`not_reported`、`uncertainties`、`conflicts`、`status`、`status_reason`、`fields`（契约字段的直接取值）、`target_paragraphs`、`non_claim_sentences`、`source_metadata`（`{"S1": {"year": "2016", "evidence": "S1/p1-b3"}}`，逐字核验）。

## 2. 输出：每条断言（`assertions.jsonl` 的一行；result.json 中的断言列表）

| 字段 | 含义 |
|---|---|
| `id`, `statement`, `subject`, `predicate`, `object`, `value`, `unit`, `conditions`, `qualifiers`, `kind`, `group`, `note` | 同输入（predicate 已规范化） |
| `predicate_iri` | `cv:` 词表 IRI |
| `predicate_original` | 你写的原始谓词（被映射时才有） |
| `evidence_type` | 规范化后的证据类型；证据含推测措辞时被改为 hypothesis，原值保存在 `evidence_type_agent` |
| `confidence` | high / medium / low / none（判据见 QUALITY_RULES.md） |
| `confidence_basis` | 可复现的判定依据（逐字证据、数值是否在证据中、证据类型、标记） |
| `atomicity` | atomic / possibly_compound / compound |
| `flags` | subject_implicit、object_implicit、subject_object_not_in_evidence、hedged_context、citation_in_evidence、polarity_mismatch |
| `verdict`, `given_claim` | 校验任务 |
| `sources` | 证据所属来源（source_id 列表，通常只有一个） |
| `merged_duplicates` | 被合并进来的重复断言 id |
| `nanopub_iri`, `content_hash` | 本地 nanopublication IRI 及 assertion+provenance 的 SHA-256 |
| `evidence[]` | 见下表 |

每条证据：

| 字段 | 含义 |
|---|---|
| `source` | source_id |
| `paragraph` | 材料自带的段落 ID（PDF：`p<页>-b<块>`；表格行：`table-N.rK`） |
| `page` | PDF 页码（只有 PDF 输入才有；JSON/XML 输入不写页码） |
| `section` | 章节标题 |
| `object` | table_row / table_header / caption（证据来自图表时） |
| `table_header` | 表格行证据对应的表头 |
| `quote` | 逐字证据片段（原文字符串，最小充分） |
| `char_start`, `char_end` | 片段在该段落文本中的字符偏移（段落文本即 `nanopub.py read` 显示的文本） |
| `sentences` | 片段覆盖的句子序号（从 1 开始） |
| `locator` | `S1/p8-b5#s1` 或 `S1/p8-b5#s1-2` |
| `prefix`, `suffix` | 片段前后各 40 个字符，用于在原文中定位（同 W3C TextQuoteSelector） |
| `quote_method` | 片段来源：agent quote verbatim / extended / trimmed / auto selected / replaced |
| `quote_agent` | 你给的引文不是逐字时，原样保留在这里 |
| `resolved` | 是否成功定位 |

## 3. 来源（`sources[]`）

`source_id`、`iri`（DOI → `https://doi.org/…`；否则 arXiv → `https://arxiv.org/abs/<id><版本>`；否则 `urn:sha256:<文件哈希>`）、`doi`、`arxiv`、`pmcid`、`version`、`version_date`、`title`、`authors`、`year`、`year_first_submitted`（只从 arXiv 号推出时）、`journal`、`volume`、`issue`、`publisher`、`license`、`sha256`、`files`（每个文件的格式与角色）、`paragraphs`、`locator`、`metadata_evidence`（每个值的出处）、`metadata_not_reported`（材料中没有的项）。

## 4. RDF 结构（`nanopubs.trig` / `.nq` / `.jsonld`）

每条断言是一个 nanopublication，`this = <base>np/<id>`，`sub = this#`：

```
sub:Head        { this a np:Nanopublication ; np:hasAssertion sub:assertion ; np:hasProvenance sub:provenance ; np:hasPublicationInfo sub:pubinfo . }
sub:assertion   { ent:<s> cv:<predicate> ent:<o> | "<value unit>" .
                  sub:claim a cv:AtomicClaim ; rdfs:label "<statement>" ; cv:subject … ; cv:predicate … ; cv:object|cv:metric … ;
                            cv:value … ; cv:unit … ; cv:condition … ; cv:qualifier … ; cv:claimKind … ; cv:polarity … . }
sub:provenance  { sub:assertion cv:evidenceType … ; cv:confidence … ; cv:confidenceBasis … ; cv:atomicity … ;
                            prov:wasDerivedFrom <paper> ; cito:citesAsEvidence <paper> ; cv:hasEvidence sub:evidence-1 .
                  sub:evidence-1 a oa:SpecificResource ; oa:hasSource <paper> ; cv:paragraphId … ; cv:locator … ; cv:page … ;
                            oa:hasSelector sub:evidence-1-quote , sub:evidence-1-position .
                  sub:evidence-1-quote a oa:TextQuoteSelector ; oa:exact … ; oa:prefix … ; oa:suffix … .
                  sub:evidence-1-position a oa:TextPositionSelector ; oa:start … ; oa:end … . }
sub:pubinfo     { <paper> dct:title … ; dct:creator "作者"… ; bibo:doi … ; dct:identifier "arXiv:…" ; pav:version … ; dct:issued …^^xsd:gYear ; dct:license … ; cv:sha256 … .
                  this dct:created …^^xsd:dateTime ; prov:wasGeneratedBy "nanopub.py 1.0 …" ; cv:caseId … ; cv:publicationStatus "local, unsigned, not published" ; cv:contentHash … . }
```

- 默认 base 是 `https://example.org/np/<case_id>/`（本地，未发布）；用 `build --base <IRI>` 替换。
- 三种序列化由同一组四元组生成，内容一致；build 会重新解析 N-Quads（安装了 rdflib 时也解析 TriG）。
- pubinfo 只写材料中找到的元数据；没有的字段不写，也不补写。
- 本 Skill 不签名、不发布到 nanopub 服务器，也不生成 Trusty URI；这些需要用户自己的密钥和服务器，在 `publicationStatus` 中如实说明。

## 5. result.json

`case_id`、`status`（success / partial / cannot_determine / failed / refused）、`status_reason`，以及 case.json `output_contract` 中的每个字段。字段名按含义映射（中英文都可以）：

| 字段名包含 | 取值 |
|---|---|
| assertion / claim / statement / finding / 断言 / 主张 / 结论 | 断言列表（第 2 节） |
| nanopub / 纳米出版 | 每条断言的 {assertion, provenance, pubinfo} |
| triple / relation / spo / 三元组 / 关系 | 精简三元组 |
| entit / subject / 实体 / 主体 | 主体和客体列表 |
| verdict / verif / 判定 / 核验 | 每条断言的判定、证据位置和置信度 |
| evidence / quote / locator / 证据 | 证据平铺列表（带所属断言 id） |
| provenance / 出处 | 每条断言的来源、证据类型和位置 |
| source / metadata / paper / 来源 / 元数据 | 来源列表（第 3 节） |
| quality / check / qc / 质量 / 校验 / 检查 | CHECK / REVIEW / FIXED 与汇总 |
| confiden / 置信 | 每条断言的置信度与依据 |
| export / file / trig / rdf / 导出 / 文件 | 导出文件路径与序列化检查结果 |
| cover / 覆盖 | 候选断言句的覆盖率 |
| stat / summary / count / 统计 | 统计 |
| not_reported / missing / 未报告 | 未报告项（含缺失的元数据） |
| uncertain / limitation / 不确定 | 不确定项、open check、review |
| change / log / history | 变更记录 |

映射不到的字段写成 null，并提示用 `/app/work/np/status.json` 的 `fields` 补上。契约里要求的文件（.trig / .nq / .jsonld / .jsonl / .csv / .md）会从 `/app/output/nanopub/` 复制到指定路径。
