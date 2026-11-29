# 受控词表（cv: 命名空间）

命名空间：`cv: <https://github.com/xhxmt/bohrium/blob/main/reading14/docs/VOCAB.md#>`。本文件即词表本身，每个术语的锚点就是它的 IRI（例如 `cv:outperforms` = `https://github.com/xhxmt/bohrium/blob/main/reading14/docs/VOCAB.md#outperforms`）。
本文件由 `python3 scripts/nanopub.py vocab > docs/VOCAB.md` 从 `PREDICATES` / `EVIDENCE_TYPES` / `CLAIM_KINDS` / `VERDICTS` 生成，与代码一致。

`closeMatch` 只在含义确实一致时给出（BFO/RO/SIO）；其余术语是本 Skill 自定义的，不声称与任何外部本体等同。

## 谓词（predicate）

方向约定：`subject` 是做出动作、拥有数值或在比较中占优的一方；`object` 是被作用、被比较或被包含的一方。

| 术语 | 定义 | closeMatch | 自动映射的同义词 |
|---|---|---|---|
| <a id="has_value"></a>`has_value` | subject (a model/method/sample/result) has the measured or reported value given in `value` | <http://semanticscience.org/resource/SIO_000300> | achieves, achieved, reaches, obtains, scores, yields, has_result, measured_as, value, 达到, 取得, 数值, 测得 |
| <a id="outperforms"></a>`outperforms` | subject performs better than object on the stated metric/condition | - | better_than, superior_to, surpasses, exceeds, beats, 优于, 超过, 胜过 |
| <a id="underperforms"></a>`underperforms` | subject performs worse than object | - | worse_than, inferior_to, 劣于, 不如 |
| <a id="comparable_to"></a>`comparable_to` | subject performs on par with object (no significant difference reported) | - | on_par_with, similar_to, matches, 相当, 持平 |
| <a id="compared_with"></a>`compared_with` | subject is compared with object without a direction of the result | - | 对比, 比较 |
| <a id="increases"></a>`increases` | subject raises the level/amount/value of object | - | improves, enhances, boosts, raises, promotes, upregulates, 提高, 提升, 改善, 增加, 增强 |
| <a id="decreases"></a>`decreases` | subject lowers the level/amount/value of object | - | reduces, lowers, suppresses, inhibits, mitigates, downregulates, 降低, 减少, 抑制 |
| <a id="no_effect_on"></a>`no_effect_on` | subject was tested and reported NOT to change object | - | does_not_affect, 无影响, 不影响 |
| <a id="causes"></a>`causes` | subject is reported as a cause of object (author-stated causal claim) | - | leads_to, results_in, induces, 导致, 引起 |
| <a id="enables"></a>`enables` | subject makes object possible | - | allows, permits, 使得, 实现 |
| <a id="correlates_with"></a>`correlates_with` | subject and object are reported as statistically associated (no causality claimed) | - | associated_with, linked_to, 相关 |
| <a id="uses"></a>`uses` | subject (method/system/study) employs object | - | employs, utilizes, based_on, relies_on, 使用, 采用, 基于 |
| <a id="part_of"></a>`part_of` | subject is a component of object | <http://purl.obolibrary.org/obo/BFO_0000050> | component_of, 属于, 组成部分 |
| <a id="has_part"></a>`has_part` | subject contains object as a component | <http://purl.obolibrary.org/obo/BFO_0000051> | consists_of, composed_of, contains, 包含, 由…组成 |
| <a id="is_a"></a>`is_a` | subject is an instance or kind of object | - | type_of, instance_of, 是一种 |
| <a id="evaluated_on"></a>`evaluated_on` | subject was evaluated on object (dataset/benchmark/task/cohort) | - | tested_on, benchmarked_on, 评估于 |
| <a id="trained_on"></a>`trained_on` | subject was trained/fitted on object | - | fitted_on, 训练于 |
| <a id="measured_by"></a>`measured_by` | subject quantity was measured with object (instrument/technique/metric) | - | characterized_by, assessed_by, detected_by, 测量, 表征 |
| <a id="requires"></a>`requires` | subject needs object | - | needs, depends_on, 需要 |
| <a id="located_in"></a>`located_in` | subject is located in object | <http://purl.obolibrary.org/obo/RO_0001025> | 位于 |
| <a id="produces"></a>`produces` | subject generates object | - | generates, outputs, 产生, 生成 |
| <a id="supports"></a>`supports` | subject (evidence/result) supports object (hypothesis/claim) | - | confirms, validates, 支持, 验证 |
| <a id="contradicts"></a>`contradicts` | subject (evidence/result) contradicts object | - | refutes, conflicts_with, 矛盾, 反驳 |
| <a id="hypothesized_to"></a>`hypothesized_to` | authors hypothesise/speculate that subject relates to object as stated | - | may_cause, 推测 |
| <a id="defined_as"></a>`defined_as` | subject term is defined as object | - | means, 定义为 |
| <a id="first_to"></a>`first_to` | subject is claimed to be the first to do object (novelty claim) | - | first, 首次 |

不在表内的谓词会保留为 `cv:<小写下划线名>`，build 时给出 REVIEW；任务限定了关系类型时，可以直接用任务给的名称。

## 证据类型（evidenceType）

| 术语 | 含义 |
|---|---|
| <a id="direct"></a>`direct` | the paper's own result/observation states the assertion |
| <a id="indirect"></a>`indirect` | the assertion is an inference from the paper's own stated results (inference written in `note`) |
| <a id="hypothesis"></a>`hypothesis` | the authors hedge (may/might/suggest/likely/推测...) - speculative |
| <a id="cited"></a>`cited` | the paper reports someone else's finding (citation marker / 'previously reported') |
| <a id="negative"></a>`negative` | the paper explicitly reports the absence of an effect/difference |
| <a id="method"></a>`method` | a description of what the authors did (design/setting), not a finding |
| <a id="background"></a>`background` | general/background statement by the authors without own evidence |

## 断言种类（claimKind）

`result`, `comparison`, `method`, `dataset`, `definition`, `background`, `limitation`, `hypothesis`, `novelty`, `conclusion`

## 校验结论（verdict）

| 术语 | 含义 |
|---|---|
| <a id="supported"></a>`supported` | 原文证据完整支持断言（主体、方向、数值、条件都一致） |
| <a id="partially_supported"></a>`partially_supported` | 一部分成立：条件、数值精度、范围或确定性（原文只是推测）不一致 |
| <a id="not_supported"></a>`not_supported` | 原文有相关内容，但不足以支持该断言 |
| <a id="contradicted"></a>`contradicted` | 原文给出与断言相反的数值或结论 |
| <a id="not_found"></a>`not_found` | 材料中找不到相关内容（写明查过的范围） |
| <a id="cannot_determine"></a>`cannot_determine` | 材料不足以判断（例如证据在没有提供的补充材料或图像里） |

## 类与其他属性

| 术语 | 用途 |
|---|---|
| <a id="AtomicClaim"></a>`cv:AtomicClaim` | assertion 图中的断言节点（rdfs:label = 断言陈述） |
| `cv:subject` / `cv:predicate` / `cv:object` / `cv:metric` | 断言节点的三元组成分（has_value 时客体是指标，记为 `cv:metric`，数值在 `cv:value`） |
| `cv:value` / `cv:unit` / `cv:condition` / `cv:qualifier` / `cv:polarity` / `cv:claimKind` | 数值、单位、适用条件、限定范围、正/负向、断言种类 |
| `cv:evidenceType` / `cv:confidence` / `cv:confidenceBasis` / `cv:atomicity` / `cv:verdict` / `cv:givenClaim` | provenance 图中描述断言的属性 |
| `cv:hasEvidence` | 断言 → 证据（`oa:SpecificResource`，带 `oa:TextQuoteSelector` 与 `oa:TextPositionSelector`） |
| `cv:sourceId` / `cv:paragraphId` / `cv:locator` / `cv:page` / `cv:section` | 证据位置 |
| `cv:sha256` / `cv:journal` / `cv:versionDate` | 论文文件哈希、期刊名、arXiv 版本日期（pubinfo 图） |
| `cv:caseId` / `cv:publicationStatus` / `cv:contentHash` | nanopublication 的生成信息；contentHash 是 assertion 与 provenance 两个图排序后的 N-Quads 的 SHA-256，**不是** Trusty URI |

外部词表：`np:`（nanopub schema）、`prov:`、`dct:`、`oa:`（W3C Web Annotation）、`cito:`、`bibo:`、`pav:`、`rdfs:`、`xsd:`。
