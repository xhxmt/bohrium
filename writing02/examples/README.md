# 最小调用示例（示意，不是正式案例结果）

`manuscript.example.md` 是为示例编写的英文摘要与引言片段，含主谓一致、冠词、不可数名词、中式英语套话、口语、术语变体（pretraining / pre-training，data set / dataset）、缩写重复定义；`glossary.example.csv` 是术语表；任务见 `case.example.json`。

```bash
mkdir -p /tmp/ex/in && cd /tmp/ex
cp SKILL_DIR/examples/manuscript.example.md in/manuscript.md
cp SKILL_DIR/examples/glossary.example.csv in/glossary.csv
cp SKILL_DIR/examples/case.example.json in/case.json
P="python3 SKILL_DIR/scripts/polish.py --work work --out out"
$P load --input in --case in/case.json      # 输出见 load_output.example.txt
$P read
cp SKILL_DIR/examples/edits.example.md work/polish/edits-1.md   # Agent 写的改动（只写改动的句子）
$P build                                    # → out/
```

| 文件 | 说明 |
|---|---|
| `load_output.example.txt` | load 输出：提示统计、术语变体、术语表禁用形式位置、缩写问题 |
| `edits.example.md` | Agent 的改动：句子 id、改文、类型、理由 |
| `manuscript_polished.example.md` | 润色后的全文（未改的句子逐字保留） |
| `changes.example.md` | 修改清单（原文—改文—类型—理由） |
| `glossary_out.example.csv` | 输出术语表：给定术语、自动发现的变体、缩写 |

把 `edits.example.md` 中 P2#s3 的 "may improve" 改成 "improves"，build 会报 `CHECK P2#s3: hedge removed (may) - the claim became stronger`。
