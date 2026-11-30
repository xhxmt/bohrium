---
name: latex-build-doctor
description: Make LaTeX projects compile and stay correct - scan the project (main file, \input/\include tree, class and template, packages, engine pdflatex/xelatex/lualatex, BibTeX or biber, figures, missing files or uninstalled packages), compile a clean copy with the right number of passes, map every error to file:line with a root-cause class and fix hint (undefined command with did-you-mean, missing package/file, missing $, extra alignment tab, unbalanced braces, environment mismatch, Unicode under pdflatex, fonts, option clash) and report cascades, then lint statically (undefined/duplicate labels, \label before \caption, \cite keys missing from .bib, unused entries, table rows with more cells than columns, $$, eqnarray, scaled tables, [h] floats, units in math) and deliver editable sources + PDF + log + a reproducible build record (engine, commands, passes, package versions, hashes) + diff + result.json. Use for LaTeX compile errors, template migration, writing a LaTeX document from a draft or notes, fixing tables/equations/cross-references/bibliographies, and reproducible LaTeX builds. 中文触发：LaTeX 编译报错、模板迁移、把稿件写成/转成 LaTeX、公式表格引用修改、可复现编译。
---

# LaTeX 写作与编译：编译得通、改得对、交得可用、复现得了（latex-build-doctor）

LaTeX 工程 → 可编译、可继续编辑的源码 + PDF + 构建记录 + 修改记录。**你负责改源码**（按任务改内容、修错误、适配模板）；扫描工程、在干净副本中编译、把报错定位到文件和行并归类、静态检查、记录构建和差异由脚本完成。

脚本 `/skills/weekly-skill/scripts/texbuild.py`（Skill 装在别处时把 `/skills/weekly-skill` 换成本文件所在目录），只需 python3 和 TeX 发行版。

## 工作流程（目标 10–20 轮；第 20 轮前完成第一次 final）

**第 1 步：扫描（只做一次）**
先完整阅读 `/input/case.json`（任务、约束、受众与格式、`output_contract` 的全部字段和文件）。`/input/task.md` 通常是面向参赛者的总题面；如果它写的是本案例的具体要求，scan 会把它并入任务一起打印，照做。
```bash
T="python3 /skills/weekly-skill/scripts/texbuild.py"
$T scan
```
把 `/input` 复制到 `/app/work/tex/src`（**只改这里**，原件留在 `/app/work/tex/orig` 用于对比），找出主文件、子文件树、文档类与选项、宏包、引擎（fontspec/xeCJK/ctex/中文 → xelatex）、参考文献工具（biblatex → biber，`\bibliography` → bibtex）、缺失的子文件/图片/.bib、**本机未安装的宏包或类**，以及 TeX 发行版版本。
**输入里没有完整的主 `.tex`**（只有 Markdown/Word/PDF 草稿、笔记、模板 `.cls`，或只有不含导言区的片段、缺 `\begin{document}` 的坏文件）：scan 会列出全部材料并说明。读材料（PDF 用 `pdftotext -layout`，.docx 用 `unzip -p X.docx word/document.xml`，.md/.txt 直接读），在 `/app/work/tex/src/` 写主文件（有模板 `.cls` 就用它），之后的 build / lint / final 都会自动找到它（或加 `--main 文件名`）。正文、数字、公式、引用只能来自材料。

**第 2 步：编译并诊断**
```bash
$T build           # 在 /app/work/tex/build 的干净副本中编译：引擎 → bibtex/biber → 引擎（直到交叉引用收敛，最多 4 遍）
$T lint            # 静态检查，不需要编译成功
```
- build 一次列出**全部**错误：`ERROR sections/intro.tex:2 [undefined_command] ... [\texbf] -- did you mean '\textbf'?`，附源码上下文；第一个错误通常是根因，后面的标"may be a cascade"；`Emergency stop`、`no output PDF` 是后果，不单独处理。另列警告：未定义引用/文献、重复标签、bib 中找不到的条目、超宽盒子（> 5pt 并给出源码行）、过大的浮动体、缺字形。
- lint 列出 `CHECK`（`\ref` 无对应 `\label`、重复标签、`\label` 在 `\caption` 之前、`\cite` 的 key 不在 .bib、表格某行单元格数超过列格式、缺文件/图片/宏包）和 `REVIEW`（`$$`、eqnarray、用 `\resizebox` 缩放表格掩盖溢出、单独的 `[h]`、数学模式中的单位、`et al.` 后的空格、引用前缺 `~`）。

**第 3 步：修改 `/app/work/tex/src` 下的源码，重复第 2 步**
- 先修第一个错误再 build；同类错误可一次改完。每轮修改后都要 build 验证，**不要只改不编译**。
- 修复要符合原文意图和模板：宏包名拼错就改正，不要删掉宏包；缺少的文献条目或图片不要编造，删除或保留引用都要在 plan.json 的 `uncertainties` 里说明；表格多出的数值不能悄悄丢弃，要说明并交作者确认。
- 未安装的宏包：优先换成已安装的等价宏包（例如 kpsewhich 能找到的），或去掉非必需的；模板类文件缺失时说明并改用 `article` 等通用类时须在 uncertainties 中写明。
- 浮动体：`\label` 放在 `\caption` 之后；三线表用 booktabs。**表格超宽**（不许缩放时）按顺序试，每试一步就 `$T build` 看 build 报出的 overfull 宽度（pt），不要另写脚本测量：① 宽度 `\textwidth` 的 `tabularx`，文字列用 `X`（或 `>{\raggedright\arraybackslash}X`）；② 长表头用 `\makecell{上半\\下半}` 换行；③ 表内 `\small`；④ `\setlength{\tabcolsep}{4pt}`。overfull ≤ 1pt 即可停止。公式：多行用 `align`，引用用 `\eqref`，单位用 `\,\mathrm{}` 或 siunitx。

**第 4 步：交付**
```bash
$T final           # 最后一次干净编译 + lint + 交付源码与 PDF + 构建记录 + 差异 + result.json
```
在 final 之前写 `/app/work/tex/plan.json`：`{"fixes": [{"file": "main.tex", "line": 2, "error": "...", "fix": "..."}], "sources": [{"item": "表 2 第 3 行 41.3", "origin": "results.csv 第 4 行", "used_at": "sec/results.tex:18"}], "uncertainties": ["..."], "output_dir": "project", "fields": {"契约字段": "值"}, "status": "success"}`。`fixes` 逐条写清"报错/问题 → 改法"；`sources` 记录你写入或改动的数字、术语、引用和图表来自哪个材料（只改编译错误、没动内容时可以省略），两者都会进入 result.json（契约里的 sources / 来源类字段直接取 `sources`）。`fields` 只用于脚本映射不到的字段；不要把已映射的字段（如修改记录、编译记录）替换成单个文件名，result.json 里应保留结构化内容。
- final 没有 CHECK 且 PDF 生成、build 输出没有 `NOT MAPPED` 的契约字段（有就在 plan.json `fields` 里给值）即收尾。final 已经做了干净编译、lint、哈希和差异记录，**不要再写脚本二次校验 PDF 或 result.json**。契约要求、你自己写好的文件（如 `sources.md`）final 不会覆盖。不要通读脚本源码，也不要手工重写 result.json。

## 规则
- **编译得通**：以 final 的干净副本编译结果为准（不是你手动编译的残留文件）；必须没有错误、没有未定义的引用和文献、交叉引用收敛。
- **改得对**：只做任务要求和修复所需的改动；公式符号、编号、表格数值、引用不得改变含义；模板必填项（标题、作者、摘要、关键词等）按模板要求补齐，材料中没有的信息用占位并在 uncertainties 中列出，不要编造。
- **交得可用**：交付完整的源码目录（含子文件、.bib、图片、本地 .cls/.sty），不是只交 PDF 或片段；目录结构保持原样。
- **复现得了**：构建记录写明引擎、参考文献工具、命令与轮次、TeX 发行版版本、宏包版本（来自日志）、输入与输出的哈希；`reproduce` 字段给出一条命令。

## 输出（`/app/output/`）
`project/`（修改后的完整源码）、`<主文件>.pdf`、`build.log`、`build_record.json`、`build_report.md`（剩余错误与警告、lint、修改的文件、每次尝试的记录）、`changes.diff`（相对原件的统一 diff）、`result.json`（全部 output_contract 字段，字段名对不上时用 plan.json 的 `"fields"`）。

## 异常
- 环境中没有 TeX 引擎：scan 报 PROBLEM，只做 lint 和静态修复，status 为 partial，并在 uncertainties 说明未能编译验证。
- 编译超时（死循环/交互提示）：build 报 TIMEOUT，检查最近修改的宏定义。
- 缺字体：改用已安装字体（`fc-list` 查看），在构建记录中写明。
- 预算：64 次调用、900 秒、单次 16384 token（含思考）；每轮集中修一类错误；第 20 轮前先 final 一次留下可交付结果，用到约 40 轮或 600 秒时停止修改、以最近一次 final 交付。

## 最终回复
3–6 行：status，引擎与编译轮次，修复的错误（按类别），仍需作者确认的项，输出位置。

更多：`README.md`、`docs/ERRORS.md`（错误类别、根因与修法）、`examples/`（示意，不是正式案例结果）。
