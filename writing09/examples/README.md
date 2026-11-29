# 最小调用示例（示意，不是正式案例结果）

`materials/` 是为本示例编写的合成材料：一个叶片病害分类实验的 `config.yaml.txt`、`train.py`、`train.log.txt`（复制后去掉 `.txt` 后缀）、`requirements.txt`、`DATA_CARD.md`、`results.csv`、`notes.md` 和任务 `case.json`。其中故意设置了：配置默认学习率 0.01 与实际运行的 0.005（日志）不一致、`timm` 未固定版本、只做了一次运行（"计划 3 个种子"不算已完成）、笔记里记录的具体失效场景。

```bash
mkdir -p /tmp/ex && cd /tmp/ex && cp -r SKILL_DIR/examples/materials in && mv in/config.yaml.txt in/config.yaml && mv in/train.log.txt in/train.log
M="python3 SKILL_DIR/scripts/methods.py --work work --out out"
$M load --input in --case in/case.json        # 输出见 load_output.example.txt
$M read --facts                               # 事实编号 F1…（只 load 一次，编号才稳定）
cp SKILL_DIR/examples/section.example.md work/methods/section.md   # Agent 写的章节（含 {{F..}} 与 {{ASK}}）
cp SKILL_DIR/examples/plan.example.json  work/methods/plan.json    # 冲突处理依据
$M build                                      # → out/
```

| 文件 | 说明 |
|---|---|
| `load_output.example.txt` | load 的输出：材料分类、关键事实、冲突、缺口 |
| `section.example.md` | Agent 写的源稿：每个值是事实引用，缺口写成 ASK |
| `plan.example.json` | 学习率冲突的处理依据 |
| `methods_section.example.md` | build 后的章节 |
| `parameters.example.csv` | 参数表：取值、来源文件:行、来源原文、冲突与处理 |
| `reproducibility_checklist.example.md` | 复现清单 |
| `questions_for_author.example.md` | 待作者确认的问题 |
