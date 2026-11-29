# academic-polish-traceable · 学术语言润色 Skill（写作02｜学术语言润色）

逐句、最小编辑地润色学术文本（英文或中文；Markdown、纯文本、LaTeX、Word .docx 原位修改），**每一处修改都记录原文、改文、修改类型和理由**，并用确定性规则逐句核对"没改坏"：数据、单位、引用、图表与公式编号、否定、限定词、量词、条件、相关与因果的区别都必须保持原样。

分工：Agent 负责改写和判断；脚本负责切句、找出可能的错误、统计术语与缩写、逐句核对改动、全文术语回扫、把修改写回原格式并生成修改清单。

## 四个问题，分别怎么解决

| 问题 | 基础 Agent 的典型做法 | 本 Skill |
|---|---|---|
| **改得对** | 整段重写，错误被换一种说法掩盖；漏改冠词、主谓一致、不可数名词 | load 逐句给出可能的错误（冠词、主谓一致、不可数名词复数、重复词、双重比较、中式英语套话、口语、标点；中文：口语、绝对化、"进行+动词"、句式杂糅、半角标点）；原文有提示却未改的句子报 REVIEW，改后仍被提示的也报 REVIEW |
| **说得像** | 术语在摘要和引言之间来回变化；缩写定义两次；英美拼写混用 | 术语表驱动（禁用形式出现即报）+ 全文变体自动发现（pretraining/pre-training、data set/dataset、大小写、英美拼写）+ 缩写检查（重复定义、先用后定义、定义后不用、未定义就反复使用）；build 后对**全文**回扫，而不只是改过的句子；按任务识别目标文体与英美拼写 |
| **没改坏** | 删掉 may/suggest 让结论变强；把 associated with 改成 leads to；顺手改数字或引用编号 | 每条改动逐项比对：数字、引用、公式与交叉引用、图表编号必须原样（CHECK）；否定丢失、限定词被删、相关改成因果（CHECK）；新增强化词或限定、量词/条件变化、名称与单位未保留（REVIEW）；改动幅度超过 55% 报 REVIEW（最小编辑） |
| **讲得清** | 只给改后全文，或一句"已润色" | 修改清单（原文、改文、类型、理由、逐词差异、改动幅度、检查结果），全部句子的原文—改文对照，术语表（含自动发现的变体与缩写）；缺类型或理由的改动报 REVIEW |

## 快速开始
```bash
P="python3 /skills/weekly-skill/scripts/polish.py"
$P load                   # 找文本/术语表/风格要求 → 切句 → 提示、术语变体、缩写问题
$P read                   # 句子 id + 提示（--hints 只看有提示的句子，--terms 看术语与缩写）
# 写 /app/work/polish/edits-1.md：只写改动的句子（### 句子id / 改文 / > type: ...; reason: ...）
$P build                  # 逐句核对 → 全文回扫 → 写回原格式 → 修改清单 / 对照 / 术语表 → result.json
```
本地使用：加 `--work DIR --out DIR`，load 时加 `--input DIR --case DIR/case.json`。

依赖：python3 标准库。可选：LibreOffice（docx 的 PDF 预览）、xelatex/pdflatex（tex 的 PDF 预览）。

## 输入与输出

- 输入：`.md/.txt/.tex/.docx`（或 case.json 中的文本字段）；术语表（文件名含 glossary/term/术语，CSV/TSV/JSON/Markdown 表格/"A -> B" 行，列名可为 term/preferred/avoid 或 术语/推荐/禁用）；风格要求（style/guide/风格/规范）。任务中的"A → B"也会被当作术语规则。
- 代码块、公式块、参考文献列表不切句、不润色；行内公式和 LaTeX 命令在提示阶段被屏蔽，核对阶段要求逐字保留。

| 输出文件 | 内容 |
|---|---|
| `<原文件名>_polished.<原格式>` | 润色后的全文；docx 只改变动的文字，其余段落和格式不变；tex 保留全部命令 |
| `changes.md` / `.csv` / `.jsonl` | 修改清单：句子 id、章节、原文、改文、类型、理由、逐词差异、改动幅度、检查结果 |
| `comparison.md` | 全部句子的原文—改文对照 |
| `glossary.csv` | 术语表、自动发现的变体及推荐形式、缩写及首次定义位置 |
| `quality.json` | 统计、全部 CHECK/REVIEW、全文回扫结果、缩写 |
| `result.json` | `case_id`、`status`、全部 output_contract 字段（按字段名含义映射，中英文均可）、manual_confirmation、uncertainties、change_records |

## 方法要点

- **最小编辑**：Agent 只写改动的句子；未写的句子逐字保留；改动幅度按词（中文按字）的编辑距离计算。
- **语义守恒检查**：数字（千分位、负号、百分号归一化）、引用（`[1-4]`、`\cite{}`、作者-年份）、标签（Fig./Figure、Table、Eq.、表、图等同义归一）、公式与 `\ref{}`；否定、限定（may/might/suggest/可能/有望…）、强化（prove/clearly/significantly/证明/显著…）、量词与限制语（only/few/a few/at least/仅/约…）、条件（if/unless/当…时）、相关→因果。全部规则见 `docs/RULES.md`。
- **全文一致性**：build 在改后的全文上重新计算术语变体和缩写，确认统一结果真正覆盖了每一处。

## 自查方法
```bash
python3 bench/polish_selftest.py          # 提示、守恒检查、术语/缩写、英美拼写、md/docx/tex 端到端
```

## 本地对照（基础 Agent vs 加载本 Skill）

自建的 3 个模拟案例（英文摘要与引言 + 术语表、中文基金申请书 Word 稿、LaTeX 美式英语），deepseek-v4.1-flash，预算与题面相同，每种条件 2 次：

| | base | 加载本 Skill |
|---|---|---|
| 检查项通过 | 58/60 | **60/60** |
| 平均请求数 | 47.7 | 32.3 |
| 平均用时 | 578 s | 267 s |
| 修改清单 | 格式不固定，无守恒核对 | 每条有类型、理由、逐词差异和守恒检查结果 |

逐次记录、检查项定义和局限见 `bench/agent_sim/RESULTS.md`。这些是自建的模拟案例和打分脚本，不是组织方的正式案例或白板。

## 目录
```
SKILL.md                    Agent 使用说明（触发描述、工作流、润色规则）
scripts/polish.py           load / read / build
scripts/plib/rules.py       提示规则、守恒检查、术语变体、缩写、英美拼写
scripts/plib/manuscript.py  md/tex/docx 读写、切句、引用标记、docx 原位差异写回（来自本作者写作04作品）
scripts/plib/caseio.py      case.json / output_contract 处理（来自本作者阅读系列作品）
docs/RULES.md               每条规则的含义、级别和例子
examples/                   最小调用示例（示意，不是正式案例结果）
bench/polish_selftest.py    规则自测
bench/agent_sim/            本地对照模拟：案例生成、harness、打分脚本与结果
```

## 适用范围与限制

- 提示是启发式的：只覆盖常见错误类型，会有漏报（尤其是没有固定模式的主谓一致和时态错误）和少量误报；最终判断由 Agent 做，误报可用 `keep` 说明保留。
- 守恒检查基于词表与模式，能发现"删掉了 may""把相关改成因果"，但无法判断同义替换是否改变了专业含义（如 accuracy → precision）；这类问题需要 Agent 和作者判断。
- 中文切句以句末标点为准；中英混排的术语按原样保留。
- 英美拼写词表覆盖常见学术词汇（-ise/-ize、-our/-or、-lled/-led、-tre/-ter 等），不是完整词典。

## 维护

- 版本：polish.py 1.0（2026-11）。新增提示规则：`plib/rules.py` 的 `EN_HINTS` / `ZH_HINTS`；新增守恒类别：`invariants`；新增英美拼写：`UK_WORDS`。
- 问题与改进：GitHub 仓库 issue（链接见 `GITHUB_URL.txt`）。

示例与测试文本是为本 Skill 编写的合成文本。
