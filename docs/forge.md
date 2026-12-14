# forge：流程在内，闸门在外

`claimforge forge` 把两种东西拼在一起：

- **内**：26 个阶段、9 个阶段组的科研流程。形状取自 [AutoPaperBot](https://github.com/ouyangyipeng/AutoPaperBot)（MIT），
  它是提示词驱动的；这里把阶段落成可执行的状态机。
- **外**：claimforge 的闸门。稿件里任何一个没有出处的小数，都会让阶段**无法关闭**。

没有任何一步调用模型。干活的仍然是 agent；这里只决定"这一阶段能不能算完成"。

## 阶段

| 组 | 阶段 | 过闸 |
|---|---|---|
| A 研究定义 | TOPIC_INIT、PROBLEM_DECOMPOSE | — |
| B 文献发现 | SEARCH_STRATEGY、LITERATURE_COLLECT、LITERATURE_SCREEN、KNOWLEDGE_EXTRACT | — |
| C 知识综合 | SYNTHESIS、HYPOTHESIS_GEN、THEORETICAL_BOUNDS | — |
| D 实验设计 | EXPERIMENT_DESIGN、CODE_GENERATION、RESOURCE_PLANNING | — |
| E 实验执行 | EXPERIMENT_RUN、ITERATIVE_REFINE | — |
| F 分析与决策 | RESULT_ANALYSIS、RESEARCH_DECISION | — |
| G 论文撰写 | PAPER_OUTLINE、PAPER_DRAFT、PEER_REVIEW、PAPER_REVISION | **是** |
| H 稿件 | QUALITY_GATE、KNOWLEDGE_ARCHIVE、EXPORT_PUBLISH、CITATION_VERIFY | **是** |
| I 审核迭代 | THIRD_PARTY_REVIEW、REBUTTAL | **是** |

过闸的含义：`PAPER_OUTLINE` 之后的阶段，必须先 `forge check` 得到 PASS 或 WARN。
REJECT 时 `forge stage` 直接报错，状态不前进。

## 用法

```console
claimforge forge init 项目目录
cd 项目目录

# agent 干活，把结果写进 results/、稿件写进 paper/main.tex 或 spec.md
claimforge forge check .
#   → 扫 results/ 生成 manifest（若为空）
#   → 审计稿件
#   → 写 pipeline/verdict.json

claimforge forge stage . TOPIC_INIT
claimforge forge stage . PAPER_DRAFT   # 没有 PASS/WARN 会被拒绝
claimforge forge status .
```

在 OpenCode 里，这四个动作对应 `claimforge_forge_init/check/stage/status` 工具，
agent 可以在写作中途调用，而不是等写完了再查。

## 目录

```
项目/
├── plans/           阶段的计划与决定
├── results/         实验结果（manifest 的来源）
├── docs/            文献与构想
├── paper/           稿件（main.tex 或改用 spec.md）
├── pipeline/
│   ├── state.json   已完成的阶段、最近一次判决
│   └── verdict.json 最近一次闸门的完整输出
├── manifest.json    数字的唯一来源
├── allowlist.txt    正文中推导的数字，写理由
├── spec.md          若不用 LaTeX，就把论文写在这里
└── PIPELINE.md      本流程的说明
```

## 与上游的关系

AutoPaperBot 提供的是"怎么把研究做完"的规程；本项目提供"凭什么说做完了"的检验。
两者目录约定天然兼容：它的 `results/` 就是这里的 manifest 来源。

AutoPaperBot 是 MIT；本项目自 v1.1.0 起为 AGPL-3.0-or-later + 商业双许可。
