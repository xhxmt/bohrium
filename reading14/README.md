# nanopub-claim-evidence · 断言—证据—来源 Nanopublication Skill（阅读14｜Nanopublication）

把论文段落拆成**一条条可独立判断真假的科研断言**，每条绑定**最小充分的逐字证据**与**精确位置**，记录**有出处的来源元数据**，导出 **TriG / N-Quads / JSON-LD** nanopublication 以及 JSONL/CSV 断言表。也可以对给定断言做核验（supported / partially_supported / contradicted / not_found）。

本 Skill 的定位是 **Nanopublication 生成 + 证据绑定 + 质量检查** 这一具体环节：Agent 负责阅读和拆分，脚本负责所有可以机械验证的部分。不签名、不发布到 nanopub 服务器，也不生成 Trusty URI（这些需要用户自己的密钥和服务器，输出中如实标注为 `local, unsigned, not published`）。

## 四个问题，分别怎么解决

| 问题 | 基础 Agent 的典型做法 | 本 Skill |
|---|---|---|
| **拆得细** | 把摘要的一句话（"PCE 23.9%，Voc 1.165 V，Jsc 24.46，FF 83.4%"）塞进一条断言；条件丢失 | 一条断言 = 主体 + 谓词 + 客体/数值 + 它自己的条件；`respectively`、`;`、≥4 个数值、>45 词直接报 CHECK，两个谓语从句报 REVIEW；同句拆出的断言用 `group` 关联 |
| **对得上** | 证据是整段原文或改写过的句子；没有位置或只写"见第 3 节" | 引文逐字核验（容忍大小写、连字符、上下标）；整段引用自动裁成最小句子窗口，缺数值的短语自动扩到含数值的句子；记录段落 ID、句号、字符偏移、页码、前后文；表格行单独可引用（`table-2.r7`） |
| **追得回** | DOI/年份凭记忆补写；arXiv 版本号缺失；把根 DOI 套到另一篇 | 元数据只取材料中有的值，每个值记录出处（JATS `<pub-date>`、PDF 首页 arXiv 标记、文件元数据…），缺失项写明 `NOT IN MATERIAL`；论文 IRI 用 DOI → arXiv+版本 → 文件 SHA-256 |
| **读得懂** | 手写 JSON 字段不统一，RDF 语法错误，三元组与文字描述不一致 | 同一组四元组生成 TriG/N-Quads/JSON-LD，build 时重新解析；Head/assertion/provenance/pubinfo 四图结构；证据用 W3C Web Annotation 选择器（`oa:TextQuoteSelector` + `oa:TextPositionSelector`）；谓词来自受控词表（`docs/VOCAB.md`，同义词自动映射） |

另外两项自动检查：推测措辞（may/suggest/可能…）出现在证据里、却标成 direct 的断言，自动降为 `hypothesis`；证据有引用标记（[12]、previously reported）却标成 direct、证据与断言极性不一致、主体不在证据中，都报 REVIEW。置信度按固定判据重算，并写出依据（`confidence_basis`）。

## 快速开始
```bash
N="python3 /skills/weekly-skill/scripts/nanopub.py"
$N load                                   # 读入材料 → 来源元数据（含出处）+ 候选断言句 + 草稿 result.json
$N read --source S1                       # 带段落 ID 的正文（--part 2 继续；--section；--paragraph ID 逐句编号）
# 写 /app/work/np/claims-S1-1.json（格式见 SKILL.md / docs/SCHEMA.md），读一部分写一个
$N build                                  # 核验 → 质量检查 → 导出 → result.json
$N validate                               # 重新解析三种 RDF 导出
```
本地使用：加 `--work DIR --out DIR`，load 时加 `--input DIR --case DIR/case.json`；`build --base https://your.base/` 替换默认的 `https://example.org/np/<case>/`。

只依赖 python3 标准库。PDF 解析依次尝试 pdfplumber / PyMuPDF / poppler（pdftotext、pdfinfo），扫描件用 tesseract OCR；RDF 自检在有 rdflib 时使用 rdflib，没有时用内置的 N-Quads 解析器。

## 输出

`/app/output/nanopub/`：

| 文件 | 内容 |
|---|---|
| `nanopubs.trig` | 每条断言一个 nanopublication（Head / assertion / provenance / pubinfo） |
| `nanopubs.nq` | 同一组四元组，N-Quads（逐行，最容易被下游程序读取） |
| `nanopubs.jsonld` | 同一组四元组，JSON-LD 命名图 |
| `assertions.jsonl` | 每行一条断言：三元组、数值、条件、证据（locator / 页码 / 偏移 / 逐字片段）、证据类型、置信度及依据、flags |
| `assertions.csv` | 每条证据一行的平铺表 |
| `quality.json` | CHECK / REVIEW / FIXED、每条断言的判定依据、覆盖率 |
| `report.md` | 人可读的报告：来源、统计、逐条断言与证据、质量检查 |

`/app/output/result.json`：`case_id`、`status`、`status_reason` 和 case.json 契约里的全部字段（按名称含义映射，中英文均可，见 `docs/SCHEMA.md` 第 5 节），另含 sources、stats、uncertainties、not_reported、change_records。

## 方法要点

- **断言粒度判据**：见 `docs/QUALITY_RULES.md` 第 1 节。范围值（20–25 °C）算一个值，条件里的数字不计入。
- **最小充分证据**：先保证充分（含数值、含主体或客体），再求最小（最短句子窗口）；所有调整都写进 `quote_method`，Agent 的原引文保存在 `quote_agent`。
- **证据类型**：direct / indirect / hypothesis / cited / negative / method / background，和置信度规则一起见 `docs/QUALITY_RULES.md`。
- **去重与合并**：主体、谓词、客体、数值、条件规范化后相同的断言自动合并，证据并入；Jaccard > 0.85 的近似重复报 REVIEW。
- **跨篇**：一条断言只用一篇论文的证据，跨篇比较必须显式标记 `cross_paper`；同一篇论文的多种格式（JSON + JATS XML）归为一个来源。
- **覆盖**：load 列出候选断言句（结论性提示词 + 数值/指标），build 报告覆盖率和未覆盖的句子；任务点名段落时逐句检查覆盖。

## 目录

```
SKILL.md                    Agent 使用说明（触发描述、工作流、规则）
scripts/nanopub.py          load / read / build / validate
scripts/kg.py               材料读入层（JSON 任意结构、JATS XML、Markdown、PDF → 来源 + 段落），来自本作者阅读15 作品
scripts/pdfdoc/             PDF 解析器（版面、章节、表格、OCR），来自本作者阅读01 作品
docs/SCHEMA.md              字段字典（输入、输出、RDF 结构、result.json 映射）
docs/VOCAB.md               受控词表：谓词、证据类型、断言种类、校验结论，及外部本体对应
docs/QUALITY_RULES.md       拆分、证据、主体、极性、置信度、元数据、覆盖、序列化判据
examples/                   最小调用示例与 20 条断言样例（示意，不是正式案例结果）
bench/np_selftest.py        规则自测（39 项）
bench/selftest.py, make_hard_cases.py   PDF 解析器自测
bench/agent_sim/            本地对照模拟：3 个自建案例、harness、打分脚本与结果
```

## 自查方法
```bash
python3 bench/np_selftest.py --pdf any.pdf          # 规则自测；装了 rdflib 时另外检查三种序列化的四元组是否一致
python3 bench/make_hard_cases.py /tmp/hard && python3 bench/selftest.py /tmp/hard   # PDF 解析器
```

## 本地对照（基础 Agent vs 加载本 Skill）

自建的 3 个模拟案例（PDF 断言拆分、JSON+XML 断言拆分、给定断言校验），deepseek-v4.1-flash，预算与题面相同，每种条件 2 次：

| | base | 加载本 Skill |
|---|---|---|
| 检查项通过 | 53/68 | **68/68** |
| 引文逐字率 | 62–100%（sim-a 62%，sim-c 67–76%） | 每次 100% |
| 平均请求数 | 57.0（3 次触到预算上限） | 29.7 |
| 平均用时 | 696 s | 262 s |

逐次记录、检查项定义和局限见 `bench/agent_sim/RESULTS.md`。这些是自建的模拟案例和打分脚本，不是组织方的正式案例或白板。

## 适用范围与限制

- 适用于英文和中文论文的 PDF（有文本层，或可以 OCR 的扫描件）、JATS XML、任意段落列表结构的 JSON、Markdown/TXT；单篇或多篇。
- 断言的措辞、谓词选择和证据类型是 Agent 对原文的理解；脚本核验的是引文、位置、数值、元数据和序列化，不判断科学上是否正确。
- 推测词、引用标记和否定词的检测基于词表，可能有漏报或误报（例如 "indicate" 在一些学科中是直接结论）；因此大多数这类问题报 REVIEW，只有证据片段本身含推测词时才自动降级。
- 图像中的数值（没有文本层的图）和补充材料无法读取；这类断言会缺少证据，脚本会如实报告，不会生成。
- 字符偏移针对 `nanopub.py read` 显示的段落文本（空白已规范化）；在原 PDF 中定位时，用页码 + 块 ID + `prefix/quote/suffix`。
- 本地 IRI（`https://example.org/np/...`）仅用于本地标识；发布前用 `--base` 换成自己的命名空间，并用 nanopub 工具签名。

## 维护

- 版本：nanopub.py 1.0（2026-11）。词表扩充：编辑 `scripts/nanopub.py` 中的 `PREDICATES`（定义、closeMatch、同义词），再运行 `python3 scripts/nanopub.py vocab > docs/VOCAB.md` 重新生成词表文档。
- 问题与改进：GitHub 仓库 issue（链接见 `GITHUB_URL.txt`）。

示例数据来源：`examples/` 中的 20 条断言样例引用 Cai et al., *Molecules* 2026, 31(19), 3485, doi:10.3390/molecules31193485（CC BY 4.0），只引短句并注明位置。
