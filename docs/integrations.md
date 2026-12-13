# 与生成器对接：谁负责写，谁负责拒

这些工具解决的是**写**的问题，claimforge 解决的是**能不能出**的问题。它们都停在 markdown
草稿上，而草稿里的数字是敲进去的。`claimforge adopt` 是两者之间的桥。

## 已核实的项目（star / 许可证，2026-12-14）

| 项目 | star | 许可证 | 产出 | 接法 |
|---|---:|---|---|---|
| All-Hands-AI/OpenHands | 95,484 | MIT | 可执行任务的 agent | 让它把结果写成 markdown，再 adopt |
| stanford-oval/storm | 32,050 | MIT | 多视角检索 + 大纲 + 长文 | `storm` 生成的文章 → `claimforge adopt` |
| assafelovic/gpt-researcher | 31,166 | Apache-2.0 | planner/executor 研究报告 | 报告 `.md` → adopt |
| aiming-lab/AutoResearchClaw | 15,077 | MIT | 从想法到论文的流水线 | 已有 PR #345 接入地学提示词与声明审计 |
| SakanaAI/AI-Scientist | 15,118 | **NOASSERTION** | 想法 → 实验 → 论文 | 只借鉴流程；许可证未明示，不复制代码 |
| Future-House/paper-qa | 9,772 | Apache-2.0 | 带出处的文献问答 | 作为 manifest 的人工来源 |
| SamuelSchmidgall/AgentLaboratory | 5,966 | MIT | 角色分工的科研 agent | 草稿 → adopt |

许可证是逐个用 GitHub API 查的；`AI-Scientist` 是 `NOASSERTION`，因此这里只描述思路，不引用其代码。

## 契约

```
任何生成器 ──► draft.md（数字已写死）
                   │
        claimforge adopt draft.md -m manifest.json --emit spec.md
                   │
        每个小数：能对上清单 → 变成 {{槽位}}；对不上 → 点名
                   │
        claimforge build spec.md -m manifest.json
                   │
              PASS / WARN / REJECT
```

`adopt` 只做三件事，不做第四件：

1. 找出草稿里的每个小数；
2. 在清单里找唯一匹配，替换成 `{{slot:.Nf}}` 或 `{{slot:.N%}}`（会吃掉原来的 `%`）；
3. 有歧义或多候选的**原样保留**并列出。

它不猜、不改写句子、不补数据。

```console
$ claimforge adopt report.md -m manifest.json --emit spec.md
  第  12 行       0.917  →  {{experiment.auc_random:.3f}}
  第  12 行       0.877  →  {{experiment.auc_blocked:.3f}}
  第  14 行       0.913  ✗  清单里没有
可替换 42 · 有歧义 1 · 无出处 3
```

退出码：无出处为 0 时返回 0，否则 1——可以直接当 CI 或批处理的门。

## 桌面端

工作台里是 `文件 → 导入草稿…`：选草稿、看报告、确认后写回 `spec.md`。之后照常构建。

## 从打包客户端借来的部分

逆向 `ClawsGO-1.1.5-x64.exe`（7z 容器，373 MB）得到的结构：Electron 壳 + 自带 `node/` 与
`git/` + `resources/daemon`（Node 守护进程，含 Claude Agent SDK）+ `app-update.yml`
（electron-updater 自动更新）+ `elevate.exe`。可借鉴的是**打包形态**，不是代码：

| 它的做法 | 本项目的对应 |
|---|---|
| 自带运行时，不要求用户装 Python | PyInstaller 单文件 exe（11.1 MB） |
| 设置持久化 | `%APPDATA%\claimforge-studio\settings.json` |
| 自动更新 | 未做——需要 release feed，会先走人工确认 |
| 日志与崩溃线索 | 轮转日志 `studio.log` + `studio-error.txt` |
| 安装器 | 未做；当前是免安装 exe |

没有复制任何代码，也没有把 Electron/Node 引入依赖链。
