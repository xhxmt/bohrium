# 错误类别、根因与修法

由 `scripts/texbuild.py` 的 `ERR_RULES` / `WARN_RULES` / `lint_project` 生成和对应；改规则时同时改这里。

## 1. 编译错误（build / final）

每个错误给出：文件、行号（`-file-line-error` 的 `file:line:`、`l.<n>` 行，或对缺失文件反查 `\usepackage`/`\input`/`\includegraphics` 所在行）、类别、修法、日志上下文和源码上下文。第一个错误通常是根因；之后的错误标为"可能是级联"；`Emergency stop` / `no output PDF` 标为后果。未定义命令给出最相近的常用命令（`\texbf` → `\textbf`），缺失的 .sty 给出最相近的常用宏包（`amsmth` → `amsmath`）。

| 类别 | 匹配的报错 | 根因与修法 |
|-|-|-|
| `undefined_command` | `Undefined control sequence` | a command is not defined: misspelt, or its package is not loaded (check the token at the end of the l.<n> line) |
| `missing_file` | `LaTeX Error: File `([^']+)' not found` | file not found: install the package / add the file, or fix the name/path |
| `bad_option` | `LaTeX Error: Unknown option `([^']+)' for package `([^']+)'` | package option not supported by this version |
| `missing_dollar` | `Missing \$ inserted` | math-only command or ^/_ used in text mode; wrap in $...$ or escape the character |
| `extra_tab` | `Extra alignment tab has been changed to \\cr` | a table row has more & cells than the column specification |
| `misplaced_tab` | `Misplaced alignment tab character &` | & outside a tabular/align environment; escape as \& |
| `brace` | `Missing \} inserted\|Extra \}, or forgotten\|Missing \{ inserted\|Too ` | unbalanced braces |
| `runaway` | `Runaway argument\|Paragraph ended before .* was complete\|File ended w` | an argument is not closed (missing } or blank line inside an argument) |
| `env_mismatch` | `LaTeX Error: \\begin\{(\w+)\} on input line (\d+) ended by \\end\{(\w+` | \begin/\end mismatch |
| `undefined_env` | `LaTeX Error: Environment (\S+) undefined` | environment not defined: load its package or fix the name |
| `redefined` | `LaTeX Error: Command (\S+) already defined` | command defined twice (two packages or \newcommand clash); use \renewcommand or drop one package |
| `option_clash` | `LaTeX Error: Option clash for package (\S+)` | package loaded twice with different options (often by the class); pass options via \PassOptionsToPackage before \documentclass |
| `unicode` | `LaTeX Error: Unicode character (.) \(U\+([0-9A-F]+)\)` | character not available with pdflatex: use xelatex/lualatex, or an ASCII/LaTeX equivalent |
| `unicode` | `Package inputenc Error: Unicode character` | character not available with pdflatex: use xelatex, or replace the character |
| `font` | `Package fontspec Error: The font \"([^\"]+)\" cannot be found` | font not installed: use an installed font (fc-list) or ship the font file |
| `font` | `Font .* not loadable\|Font \\\S+ .* not loadable` | TFM/font not available |
| `missing_item` | `LaTeX Error: Something's wrong--perhaps a missing \\item` | list environment without \item, or \\ in the wrong place |
| `no_line_end` | `LaTeX Error: There's no line here to end` | \\ used at the start of a paragraph or after a vertical command |
| `preamble_only` | `LaTeX Error: Can be used only in preamble` | a preamble-only command (\usepackage…) appears after \begin{document} |
| `no_begin_document` | `LaTeX Error: Missing \\begin\{document\}` | text before \begin{document} or a broken preamble |
| `macro_param` | `Illegal parameter number in definition` | # in a macro definition or text; escape as \# |
| `double_script` | `Double subscript\|Double superscript` | x_a_b: use x_{a_b} or braces |
| `math_delim` | `Display math should end with \$\$\|Bad math environment delimiter` | mismatched math delimiters |
| `extra_brace_arg` | `Argument of .* has an extra \}` | fragile command inside a moving argument or unbalanced braces |
| `missing_file` | `I can't find file `([^']+)'` | file not found |
| `emergency_stop` | `Emergency stop` | fatal error; see the first error above |
| `no_pdf` | `Fatal error occurred, no output PDF file produced` | compilation failed |
| `capacity` | `TeX capacity exceeded` | infinite recursion (a macro calls itself) or huge input |

## 2. 警告

| 警告类别 | 匹配 |
|-|-|
| `undefined_citation` | `Citation `([^']+)' on page \d+ undefined\|Citation '([^']+)' on page \d+ undefin` |
| `undefined_reference` | `Reference `([^']+)' on page \d+ undefined` |
| `duplicate_label` | `Label `([^']+)' multiply defined` |
| `undefined_refs_summary` | `There were undefined references` |
| `rerun` | `Label\(s\) may have changed\. Rerun` |
| `overfull_hbox` | `Overfull \\hbox \((\d+(?:\.\d+)?)pt too wide\)` |
| `overfull_vbox` | `Overfull \\vbox \((\d+(?:\.\d+)?)pt too high\)` |
| `float_too_large` | `Float too large for page by (\d+(?:\.\d+)?)pt` |
| `float_specifier` | ``h' float specifier changed to `ht'` |
| `font_shape` | `Font shape `([^']+)' undefined` |
| `missing_glyph` | `Missing character: There is no (.) in font` |
| `empty_bibliography` | `Empty `thebibliography' environment` |
| `bibtex_missing_entry` | `I didn't find a database entry for \"([^\"]+)\"` |
| `bibtex_missing_entry` | `Warning--I didn't find a database entry for \"([^\"]+)\"` |
| `biber_missing_entry` | `WARN - I didn't find a database entry for '([^']+)'` |
| `bibtex_empty_field` | `Warning--empty (\w+) in (\S+)` |

超宽盒子 > 5pt 时报告源码行（`in paragraph at lines a--b`）。

## 3. lint（静态检查）

| 级别 | 规则 |
|-|-|
| CHECK | `\ref`/`\eqref`/`\cref`… 的 key 没有对应 `\label` |
| CHECK | 同一个 `\label` 定义多次 |
| CHECK | 浮动体中 `\label` 在 `\caption` 之前，或有 `\label` 没有 `\caption` |
| CHECK | `\cite` 的 key 不在 .bib（或 thebibliography）中；有 `\cite` 却没有参考文献 |
| CHECK | 表格某行单元格数（含 `\multicolumn`）超过列格式的列数（展开 `*{n}{..}`，跳过 `@{}` `!{}` `>{}` `<{}` `[..]` 与竖线，`p{}` `m{}` `b{}` `X` `S` 计为一列） |
| CHECK | `\input`/`\include` 的文件、图片、.bib 不存在；宏包或文档类未安装（kpsewhich） |
| REVIEW | `$$…$$`；eqnarray；`\resizebox`/`\scalebox` 缩放表格或图；单独的 `[h]`；数学模式中的单位；`et al.` 后接小写；`Figure \ref` 缺不断行空格 |

## 4. 修复原则（SKILL.md 中的规则）

- 改正拼写错误的宏包名和命令名，而不是删除它们。
- 缺失的文献条目、图片、模板必填信息不编造：删除或占位都要在 uncertainties 中说明。
- 表格多出的数值不能悄悄丢弃；超宽表格调整列格式而不是缩放。
- 每次修改后在干净副本中重新编译验证。
