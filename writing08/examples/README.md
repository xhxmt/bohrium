# 最小调用示例（示意，不是正式案例结果）

文献库 `related.example.bib.txt`（使用前改名为 `related.bib`；5 篇长序列注意力论文，元数据来自公开出版信息，摘要为简短转述），本文材料 `method.example.md`、`results.example.csv`（合成），任务见 `case.example.json`。

```bash
mkdir -p /tmp/ex/in && cd /tmp/ex
cp SKILL_DIR/examples/related.example.bib.txt in/related.bib
cp SKILL_DIR/examples/method.example.md in/method.md
cp SKILL_DIR/examples/results.example.csv in/results.csv
cp SKILL_DIR/examples/case.example.json in/case.json
K="python3 SKILL_DIR/scripts/introkit.py --work work --out out"
$K load --input in --case in/case.json          # 输出见 load_output.example.txt
$K read --cards; $K read --own
cp SKILL_DIR/examples/intro.example.md work/intro/intro.md     # Agent 的源稿（引用 + 证据编号）
cp SKILL_DIR/examples/plan.example.json work/intro/plan.json   # 分组与比较矩阵
$K build
```

| 文件 | 说明 |
|---|---|
| `intro.example.md` | 源稿：`[@key]` 引用、`{{key#a2}}` 他人证据、`{{O2#s3}}` 本文证据 |
| `introduction.example.md` | 渲染后的引言与 IEEE 参考文献表 |
| `evidence_map.example.jsonl.txt` | 证据映射（前 3 句） |
| `related_work_matrix.example.csv` | 相关工作比较矩阵 |
| `verification.example.md` | 逐句核对表 |
| （运行时另生成） | `introduction.docx`、`introduction.pdf`、`introduction_preview-1.png`、`contribution_map.json`、`quality.json`、`result.json` |

把 `intro.example.md` 中 Longformer 的 "4,096 tokens" 改成 "16,384 tokens"，build 会报 `CHECK number 16,384 is not in the evidence of beltagy2020longformer`。
