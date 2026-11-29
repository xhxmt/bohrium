# latex-build-doctor · LaTeX 写作与编译 Skill（写作13｜LaTeX 写作与编译）

让 LaTeX 工程**编译得通、改得对、交得可用、复现得了**：扫描工程结构，在干净副本中按正确轮次编译，把每个报错定位到**文件:行**并给出根因类别和修法，静态检查交叉引用、文献、表格、浮动体和公式写法，最后交付可继续编辑的完整源码、PDF、构建记录和修改差异。

分工：Agent 改源码；脚本负责扫描、编译、诊断、检查、记录。

## 四个问题，分别怎么解决

| 问题 | 基础 Agent 的典型做法 | 本 Skill |
|---|---|---|
| **编译得通** | 只编译一遍就看 PDF；停在第一条错误信息上，或者在残留的 .aux 上"编译成功"；BibTeX/biber 没跑，交叉引用没收敛 | 每次都在 `/app/work/tex/build` 的干净副本中编译：引擎 → bibtex/biber → 引擎，直到没有 "Rerun" 提示（最多 4 遍）；一遍列出全部错误，第一个是根因，后续标为可能的级联，`Emergency stop` 等标为后果；错误定位到子文件和行号（`-file-line-error` + `l.<n>` + 对缺失文件反查 `\usepackage` 行），附源码上下文 |
| **改得对** | 删掉报错的宏包或整段内容让它编过；用 `\resizebox` 把超宽表格缩小；`\label` 写在 `\caption` 前导致引用编号错 | 30 类错误各有根因说明和修法（未定义命令附 did-you-mean，缺宏包附相近名称）；lint 检查 `\ref`/`\label`、重复标签、`\cite` 与 .bib、表格行单元格数与列格式（展开 `*{n}{c}`、`p{}`、`>{}`、siunitx 选项）、`\label`/`\caption` 顺序、`$$`、eqnarray、缩放表格、`[h]`、数学模式中的单位；SKILL.md 规定不得编造缺失的文献和图、不得悄悄丢弃数值 |
| **交得可用** | 只交 PDF 或一个片段；把子文件合并成一个文件 | 交付完整源码目录（子文件、.bib、图片、本地 .cls/.sty，结构不变）+ PDF + 统一 diff + 逐项修复说明 |
| **复现得了** | 不记录引擎和轮次，换台机器就编不过 | `build_record.json`：引擎、文献工具、每一步命令和返回码、轮次、是否收敛、TeX 发行版版本、日志中的宏包版本、输入与输出哈希、一条复现命令、每次尝试的历史 |

## 快速开始
```bash
T="python3 /skills/weekly-skill/scripts/texbuild.py"
$T scan        # 复制工程到 /app/work/tex/src，找主文件/子文件/类/宏包/引擎/文献工具/缺失项/未安装宏包
$T build       # 干净副本编译 + 诊断（文件:行、类别、修法、上下文）
$T lint        # 静态检查
# 修改 /app/work/tex/src 下的源码，重复 build / lint
$T final       # 最终编译 + 交付 + 构建记录 + diff + result.json
```
本地使用：加 `--work DIR --out DIR`，scan 时加 `--input DIR --case DIR/case.json`。

依赖：python3 标准库 + TeX 发行版（pdflatex / xelatex / lualatex，latexmk 可选，bibtex / biber）。`pdfinfo`（poppler）用于统计页数，可选。

## 输出（`/app/output/`）

| 文件 | 内容 |
|---|---|
| `project/` | 修改后的完整源码（结构与原工程相同） |
| `<主文件>.pdf` | 最终干净编译的 PDF |
| `build.log` | 最终编译的日志 |
| `build_record.json` | 引擎、文献工具、命令、轮次、收敛、TeX 版本、宏包版本、哈希、复现命令、尝试历史 |
| `build_report.md` | 剩余错误、警告、lint 结果、修改的文件、每次尝试 |
| `changes.diff` | 相对原件的统一 diff |
| `result.json` | `case_id`、`status`、全部 output_contract 字段（按字段名含义映射，中英文均可）、修复列表、uncertainties |

## 方法要点

- **干净副本编译**：每次 build/final 都从 `src` 重新复制，避免旧的 .aux/.bbl 掩盖问题；final 的结果就是交付的结果。
- **轮次**：首遍 → 文献工具（检测到 `\bibliography` 用 bibtex，biblatex 按 backend 用 biber）→ 重复编译直到日志中没有 "Rerun"/"Label(s) may have changed"，记录是否收敛。
- **错误分类**：见 `docs/ERRORS.md`；未定义命令和缺宏包给出最相近的正确名称。
- **引擎选择**：fontspec / xeCJK / ctex / unicode-math / 中文字符 → xelatex；luatexja → lualatex；否则 pdflatex。可以用 `--engine` 指定。

## 自查方法
```bash
python3 bench/texbuild_selftest.py        # 列格式解析、日志解析、错误定位、lint、端到端（需要 TeX）
```

## 本地对照（基础 Agent vs 加载本 Skill）

自建的 3 个模拟工程（修复无法编译的工程、迁移到本地学位论文模板、公式与宽表规范化），deepseek-v4.1-flash，预算与题面相同，每种条件 2 次；检查时在宿主机上把交付的工程复制到新目录、用 latexmk 独立重新编译：

| | base | 加载本 Skill |
|---|---|---|
| 检查项通过 | 54/60 | **58/60** |
| 用缩放/保留 `$$` 等方式"编过"、漏改模板章节层级 | 4 次 | 0 次 |
| 平均请求数 | 58.0（3 次用满 64 次） | 31.5 |
| 平均用时 | 614 s | 304 s |

逐次记录、检查项定义和局限见 `bench/agent_sim/RESULTS.md`。这些是自建的模拟工程和打分脚本，不是组织方的正式案例或白板。

## 目录
```
SKILL.md                     Agent 使用说明
scripts/texbuild.py          scan / build / lint / final
scripts/tlib/caseio.py       case.json / output_contract 处理（来自本作者阅读系列作品）
docs/ERRORS.md               错误类别、根因与修法；lint 规则
examples/                    最小调用示例（示意，不是正式案例结果）
bench/texbuild_selftest.py   规则自测
bench/agent_sim/             本地对照模拟：工程生成、harness、打分脚本与结果
```

## 适用范围与限制

- 支持 pdflatex / xelatex / lualatex 与 bibtex / biber；不处理 make4ht、arara 等其他构建工具，不运行 shell-escape（minted、外部 gnuplot）。
- 错误定位依赖 TeX 日志；宏展开深处的错误有时只能定位到调用处。
- lint 是静态的：条件编译、宏生成的标签或引用可能被误报。
- 宏包版本取自日志中的 `Package:` 行，没有打印版本的宏包不会被记录。

## 维护

- 版本：texbuild.py 1.0（2026-11）。新增错误类别：`ERR_RULES`；新增警告：`WARN_RULES`；新增 lint 规则：`lint_project`。
- 问题与改进：GitHub 仓库 issue（链接见 `GITHUB_URL.txt`）。

示例与测试工程是为本 Skill 编写的合成工程。
