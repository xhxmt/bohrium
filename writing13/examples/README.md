# 最小调用示例（示意，不是正式案例结果）

`broken_project/` 是为示例编写的小工程（`main.tex` + `sections/intro.tex` + `refs.bib.txt`，使用前改名为 `refs.bib`），故意包含：拼错的宏包名 `amsmth`、拼错的命令 `\texbf`、pdflatex 下的 Unicode 字符 `≥`、表格多一个单元格、`\label` 在 `\caption` 之前、引用不存在的图、引用 .bib 中没有的文献、单独的 `[h]`。任务见 `case.example.json`。

```bash
mkdir -p /tmp/ex && cp -r SKILL_DIR/examples/broken_project /tmp/ex/in && cd /tmp/ex && mv in/refs.bib.txt in/refs.bib
cp SKILL_DIR/examples/case.example.json in/case.json
T="python3 SKILL_DIR/scripts/texbuild.py --work work --out out"
$T scan --input in --case in/case.json
$T build; $T lint                       # 输出见 scan_build_lint.example.txt
# 按诊断修改 work/tex/src 下的文件，plan.example.json 是修复说明
$T final                                # → out/：project/、main.pdf、build.log、build_record.json、build_report.md、changes.diff
```

| 文件 | 说明 |
|---|---|
| `scan_build_lint.example.txt` | scan、第一次 build、lint 的输出：每个错误的文件:行、类别、修法（did-you-mean）与上下文 |
| `plan.example.json` | 逐条修复说明与不确定项 |
| `build_report.example.md` | final 的报告：剩余问题、修改的文件、每次尝试 |
| `build_record.example.json` | 构建记录：引擎、命令、轮次、TeX 与宏包版本、哈希、复现命令 |
| `changes.example.diff.txt` | 相对原件的 diff |
