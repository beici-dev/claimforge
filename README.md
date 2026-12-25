# claimforge

[![verify](https://github.com/beici-dev/claimforge/actions/workflows/verify.yml/badge.svg)](https://github.com/beici-dev/claimforge/actions/workflows/verify.yml)
[![harness](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/beici-dev/claimforge/badges/harness.json)](https://github.com/beici-dev/claimforge/blob/main/docs/calibration.md)

A manuscript binder with a gate. A spec may only speak through a manifest of result files: each
number is rendered by a named slot, and the build refuses to emit a paper when a decimal has no
source or was typed in by hand.

```console
$ claimforge build examples/demo/spec.md -m examples/demo/manifest.json -o build/demo
{
  "verdict": "PASS",
  "numbers": { "checked": 7, "unexplained": 0 },
  "claims":  { "checks": 4, "triggered": 0 }
}
```

Change one digit by hand and the same command writes `paper.rejected.md` instead of `paper.md`, and
exits non-zero.

![Figure 1. The claimforge number-provenance gate.](docs/overview.png)

*Figure 1. The claimforge build gate: slots from the spec are bound to a manifest of stored results, rendered at the stated precision, and audited for numeric provenance and spatial claims. A rejected build emits no paper. The gate proves provenance, not truth.*

## The problem

Two failure modes make a published number impossible to check after the fact.

**It was typed.** A decimal in a draft can drift from the value that produced it — by a rounding
step, by a copy from the log of an earlier run, by a correction applied in prose. Nothing in a
normal toolchain notices.

**It is ambiguous.** On spatially autocorrelated data one run supports several defensible scores
depending on how the split was drawn. Reporting one of them, without saying which protocol produced
it, leaves the reader unable to tell 0.922 from 0.876 — both correct, both "the AUC".

`claimforge` treats both as build errors.

## What it does

| command | result |
|---|---|
| `claimforge scan results/` | a manifest: one slot per numeric cell, each with its source file |
| `claimforge scan runs.csv --key seed` | one slot per row of a multi-row table, named by its key |
| `claimforge build spec.md -m manifest.json` | `paper.md`, `paper.docx`, `paper.audit.json` — or a refusal |
| `claimforge audit draft.md -m manifest.json` | a verdict for a paper rendered somewhere else |

A one-row CSV is a summary table and scans as `file.column`. A table with several rows is **not**
scanned without `--key`: naming a slot after a column would keep only the last row and silently
drop the rest, which is the exact class of failure this tool exists to prevent.

A spec is markdown with slots:

```markdown
On {{experiment.n_samples}} samples, random cross-validation reports AUC
{{experiment.auc_random:.3f}} while grouped folds on {{experiment.block_degrees:.1f}}-degree
blocks report {{experiment.auc_blocked:.3f}}.
```

The format spec is Python's, so the digits the renderer writes and the digits the audit checks come
from the same call and cannot drift apart.

## What it guarantees, and what it does not

There are two entry points, and only one of them knows how a number was produced. `build` renders a
spec: it records which slot produced which character range, so a decimal that merely equals a stored
value is still rejected as unbound. `audit` inspects a paper rendered elsewhere (a journal build, a
hand-edited draft): with no slot record it can only check that each decimal equals a stored value at
the stated precision. The binding guarantee below is a `build` guarantee, not an `audit` one.

| Guaranteed by `build` | Not guaranteed |
|---|---|
| Every decimal in the output was rendered by a named slot, or allow-listed with a reason | That the number is *correct* — only that it is *stored* |
| A value that merely equals a stored number is rejected as unbound | The same distinction in `audit`, which has no slot record and falls back to value matching |
| A missing slot fails the build before rendering | That integers are checked (years, counts and "25 km" would make that noisy) |
| A rejected build emits no `paper.md` and no `paper.docx` | That the prose is good, or the method sound |
| The verdict, sources and generator commit ship beside the paper | That a journal will accept the result |
| `adopt` names every binding it makes, and leaves ambiguous numbers untouched | That a unique value match is a unique *meaning* — `0.85` in prose can equal an unrelated stored result |

The honest summary: this proves **provenance**, not **truth**. It is the difference between "a slot
rendered this number" and "the number is right".

## The claim audit

`audit_numbers` is domain-neutral. `audit_claims` is a **spatial profile** — it fires on wording that
is standard in spatial prediction papers:

| rule | severity | caught |
|---|---|---|
| `unpaired_random_score` | REJECT | a random split reported with no blocked score anywhere |
| `gap_without_block_size` | REJECT | two scores and a gap, with no block size in degrees or km |
| `locatability_without_grid` | WARN | a locatability index quoted without the grid caveat |
| `symmetric_interval` | WARN | a bounded score given as `± x` instead of `[low, high]` |

Projects outside that domain can call `audit_numbers` alone.

## Design

Three ideas, one file each:

- **`manifest.py`** — the only source of numbers. `scan` reads CSV and JSON cells; nothing else is
  trusted.
- **`slots.py`** — `{{name}}` and `{{name:.3f}}`, rendered by `format`, with unknown names failing
  the build.
- **`audit.py`** — registers every stored value at one to four decimals, and at ×100 so a proportion
  may be written as a percentage. Comparison is by formatted string, not float equality, because the
  reader sees strings. URLs, DOIs and `Section 4.12`-style cross-references are blanked first; they
  are decimals that are not measurements.

Comparison by string is the point: `0.917` and `0.9170` are different claims about precision, and a
compiler should not silently treat them as the same.

## Demo

`examples/demo/` is a three-reference paper built from a one-row CSV. It exists to be broken:
replace `{{experiment.auc_blocked:.3f}}` with `0.913` and watch the build refuse.

## Harness

`eval/run.py` runs a corpus of papers through the gate and checks that each one lands on the verdict
and rule it should. It reports three numbers: how many reject cases were caught, how many good
papers were turned away, and how many failures the gate is known not to catch.

```
detection (reject cases caught): 9/9
false rejects (accept cases):    0/11
known misses (recorded, not failures): 3
```

There is also a desktop client, `app/studio.py`, with the same rows, a details pane, the paper
editor, the number table, the build verdict and the harness in one window:

```console
python app/studio.py
```

The interface is Chinese: 正文 / 预览 / 问题 / 自检.

The known misses are the integer cases and the allow-list: `65008` changed to `65009`, a year, and a
wrong derivation excused by hand all still compile. Recording them as expected outcomes is the
point — a harness that only counts its wins is a marketing document.

Which rule each case pins, and which cases changed a rule, is in [docs/calibration.md](docs/calibration.md).

## Receiving a draft from another generator

STORM, GPT-Researcher, PaperQA and the rest stop at a markdown report with typed numbers. `adopt`
turns that report into a spec: every decimal becomes a slot when the manifest has exactly one match,
and stays in place, named, when it does not.

```console
claimforge adopt report.md -m manifest.json --emit spec.md
```

See [docs/integrations.md](docs/integrations.md) for the contract and the licence of each project.

## Pipeline (forge): process inside, gate outside

`claimforge forge` lays out a 26-stage research pipeline in the shape AutoPaperBot (MIT) describes,
and refuses to close a writing stage while the manuscript contains a decimal that no result file
supports.

```console
claimforge forge init paper-project
cd paper-project
claimforge forge check .        # scan results/ → audit the manuscript → verdict
claimforge forge stage . PAPER_DRAFT   # refused without PASS or WARN
```

Stages from `PAPER_OUTLINE` onward are gated. See [docs/forge.md](docs/forge.md).

## OpenCode plugin (the client)

OpenCode is MIT and already has the mature shell: sessions, models, permissions, command palette,
desktop app. `integrations/opencode/` adds claimforge to it — nine tools, a `/paper` command, and a
primary agent named `paper` (论文代理). It adds only; every built-in agent, command and tool stays.

```powershell
cmd /c mklink /J "$env:USERPROFILE\.config\opencode\plugins\claimforge" "$env:USERPROFILE\claimforge\integrations\opencode"
```

Then open OpenCode, switch to the **论文** agent, and type what you want written.

See [integrations/opencode/README.md](integrations/opencode/README.md).

The Tk application in `app/studio.py` is kept as a legacy offline client; it is no longer the
primary surface.

The shape follows MIT-licensed harnesses of the same kind ([lm-evaluation-harness],
[SWE-bench], [promptfoo]): a case corpus, a runner, a per-case scorecard, an aggregate, and a CI
gate. The cases live in `eval/cases.json`; adding one does not require touching the runner, and no
code was copied.

[lm-evaluation-harness]: https://github.com/EleutherAI/lm-evaluation-harness
[SWE-bench]: https://github.com/princeton-nlp/SWE-bench
[promptfoo]: https://github.com/promptfoo/promptfoo

## Status

v1.3.0 — decimals, the spatial claim profile, docx with a verdict stamp, 57 tests, a 26-case
harness with a window and a badge, CI on 3.10–3.12.

Known limits, in order of how much they matter:

1. Integers are not audited. A count can still be typed.
2. The claim profile is one domain.
3. No LaTeX output; docx is enough for a reviewer, not for a typesetter.
4. No drafting. The spec is written by a person or a model; this tool decides whether it may ship.

## Licence

AGPL-3.0-or-later from v1.3.0. Releases up to v1.0.x stay Apache-2.0; that text is kept in
`LICENSE-APACHE-2.0`. A commercial licence without the AGPL network clause is available — see
[LICENSING.md](LICENSING.md).
