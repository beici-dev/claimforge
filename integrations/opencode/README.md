# claimforge as an OpenCode plugin

OpenCode (MIT) is the shell: sessions, models, permissions, command palette, terminal and desktop UI.
This plugin adds the part a general agent does not have — a compiler that refuses a paper whose
decimals have no source.

## What it registers

| tool | what it does |
|---|---|
| `claimforge_build` | compile `spec.md` against `manifest.json`; returns PASS/WARN/REJECT with line numbers |
| `claimforge_scan` | build `manifest.json` from result CSV/JSON; refuses a multi-row table without `--key` |
| `claimforge_adopt` | turn a STORM/GPT-Researcher draft into a spec, slotting every traceable decimal |
| `claimforge_audit` | audit an already rendered paper without rewriting it |
| `claimforge_harness` | score the gate itself: detection, false rejects, known misses |
| `claimforge_forge_init` | lay out the 26-stage pipeline (plans/results/paper/pipeline) |
| `claimforge_forge_check` | run the gate on the manuscript; writes `pipeline/verdict.json` |
| `claimforge_forge_stage` | mark a stage done — writing stages are refused without a PASS/WARN |
| `claimforge_forge_status` | stages done, next stage, last verdict |

Plus a `/paper` command that states the discipline before the agent starts: numbers are slots, the
build verdict is the only success signal, and a REJECT is fixed by changing the slot or the
manifest — never by editing the number.

It also registers a **primary agent** named `paper` (论文代理). OpenCode's own agents, commands,
tools, models, sessions and desktop UI are untouched: the plugin only adds.

## Use it

1. Open OpenCode (desktop or terminal).
2. Switch the agent to **论文** (`paper`).
3. Type the paper you want, in one sentence.

That is the whole flow: the agent reads `results/`, writes `spec.md`, and calls
`claimforge_build`; the gate decides whether the stage may close.

If the agent does not appear in a running session, run `/reload` once — plugin files are watched,
but a session holds the registry it started with.

## Install

The plugin is loaded from the global plugins directory. Point it at this folder:

```powershell
# where OpenCode looks for plugins
$target = "$env:USERPROFILE\.config\opencode\plugins\claimforge"
# remove an old copy first, then link this folder (one source of truth)
$repo = "$env:USERPROFILE\claimforge"  # adjust if the repository is elsewhere
cmd /c mklink /J "$target" "$repo\integrations\opencode"

# the agent is a Markdown file, hot-reloaded by OpenCode
New-Item -ItemType Directory -Force "$env:USERPROFILE\.config\opencode\agents" | Out-Null
Copy-Item "$repo\integrations\opencode\agents\paper.md" "$env:USERPROFILE\.config\opencode\agents\paper.md" -Force
```

The agent appears in `/agents` as **论文**. Its id is `论文`, so a one-shot run is
`opencode run --agent 论文 "…"`.

## Paths

| variable | default | meaning |
|---|---|---|
| `CLAIMFORGE_HOME` | `%USERPROFILE%\claimforge` | repository root; the harness runs `eval/run.py` here |
| `CLAIMFORGE_CLI` | `<home>\.venv\Scripts\claimforge.exe` | the CLI the tools call |
| `CLAIMFORGE_PYTHON` | `<home>\.venv\Scripts\python.exe` | interpreter for the harness |

Set them in the environment if the repository lives elsewhere.

## Example

```
/paper build
```

The agent calls `claimforge_build`, reads the verdict, and if it is REJECT it names the line and the
missing source instead of "fixing" the prose.

## Why this shape

The desktop client in `app/studio.py` still works, but a mature shell is a solved problem and a
better one than a Tk window: OpenCode already has sessions, model selection, permissions, a command
palette, and a desktop build. claimforge should be a tool inside that shell, not a second shell.
