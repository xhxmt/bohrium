# 最小调用示例（示意，不是正式案例结果）

输入：`manuscript.example.md`（英文短稿，顺序编码制，编号乱序、有悬空引用 [9]、一条文献库里没有的条目 [7]、段末堆引用、3 句缺来源的论断）+ 文献库 `library.example.bib.txt`、`export.example.ris.txt`、`cnki.example.txt`（含预印本/正式版、中英文题名对、同名作者同年的另一篇、会议版与期刊转载版）。任务见 `case.example.json`。

```bash
mkdir -p /tmp/ex/in && cd /tmp/ex
cp SKILL_DIR/examples/manuscript.example.md in/manuscript.md
cp SKILL_DIR/examples/library.example.bib.txt in/library.bib
cp SKILL_DIR/examples/export.example.ris.txt in/export.ris
cp SKILL_DIR/examples/cnki.example.txt in/cnki.txt
cp SKILL_DIR/examples/case.example.json in/case.json
C="python3 SKILL_DIR/scripts/cite.py --work work --out out"
$C load --input in --case in/case.json          # 输出见 load_output.example.txt
$C read                                          # 逐句 id + 已解析的引用
cp SKILL_DIR/examples/plan.example.json work/cite/plan.json   # Agent 的决定
$C build                                         # → out/
```

| 文件 | 说明 |
|---|---|
| `load_output.example.txt` | load 的控制台输出：合并、待定对、悬空引用、不在文献库中的条目、元数据差异、编号顺序、段末堆引用、缺来源句与候选 |
| `plan.example.json` | Agent 写的决定：补引用（带依据）、删除不支持的引用、处理悬空引用、保持分开的版本、逐条核对结论、证据不足的论断 |
| `manuscript_revised.example.md` | 修订稿：按首次出现重新编号，GB/T 7714-2015 顺序编码制文献表 |
| `citation_map.example.csv` | 每个引用点：句子、记录、新编号、原标记、改动、核对结论、依据 |
| `report.example.md` | 人可读报告：未决项、引用点、文献表、编号变化、合并依据、元数据更正 |

文献元数据来自公开出版信息；摘要文字是为示例写的简短转述；稿件是为示例写的。
