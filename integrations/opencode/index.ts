// claimforge for OpenCode.
//
// OpenCode is the shell (MIT): sessions, models, permissions, command palette.
// claimforge supplies the one thing a general agent cannot: a paper that refuses to
// compile when a decimal has no source.
//
// Tools shell out to the local claimforge CLI. Nothing here calls a model or the network.

import { Plugin } from "@opencode/plugin"
import { execFile } from "node:child_process"
import { promisify } from "node:util"
import { existsSync } from "node:fs"
import path from "node:path"

const run = promisify(execFile)

const CLAIMFORGE_HOME = process.env.CLAIMFORGE_HOME ?? "D:\\claimforge"
const PYTHON = process.env.CLAIMFORGE_PYTHON ?? path.join(CLAIMFORGE_HOME, ".venv", "Scripts", "python.exe")
const CLI = process.env.CLAIMFORGE_CLI ?? path.join(CLAIMFORGE_HOME, ".venv", "Scripts", "claimforge.exe")

async function command(file: string, args: string[], cwd?: string, timeout = 180_000) {
  try {
    const { stdout, stderr } = await run(file, args, { cwd, timeout, windowsHide: true })
    return { code: 0, text: [stdout, stderr].filter(Boolean).join("\n").trim() }
  } catch (error: any) {
    const text = [error?.stdout, error?.stderr].filter(Boolean).join("\n").trim()
    return { code: typeof error?.code === "number" ? error.code : 1, text: text || String(error?.message ?? error) }
  }
}

function projectDir(input: any, ctx: any): string {
  return input?.directory || ctx.location.directory
}

export default Plugin.define({
  id: "claimforge",
  async setup(ctx) {
    await ctx.tool.transform((editor) => {
      editor.namespace({
        name: "claimforge",
        description:
          "Compile and audit a paper: every decimal must come from manifest.json, and a build that cannot trace one refuses to emit a document.",
      })

      editor.add({
        name: "build",
        description:
          "Compile spec.md against manifest.json in a claimforge project. Returns the verdict (PASS/WARN/REJECT), the numbers checked and any issue with its line number.",
        input: {
          type: "object",
          properties: {
            directory: { type: "string", description: "Project directory; defaults to the current location." },
            docx: { type: "boolean", description: "Also render paper.docx (default true)." },
          },
          additionalProperties: false,
        },
        execute: async (input: any, context: any) => {
          const dir = projectDir(input, ctx)
          const args = ["build", "spec.md", "-m", "manifest.json", "-o", "build"]
          const allowlist = path.join(dir, "allowlist.txt")
          if (existsSync(allowlist)) args.push("--allowlist", allowlist)
          if (input?.docx === false) args.push("--no-docx")
          const result = await command(CLI, args, dir)
          return {
            content: `claimforge build (exit ${result.code})\n${result.text}`,
            metadata: { exit: result.code, directory: dir },
          }
        },
      })

      editor.add({
        name: "scan",
        description:
          "Build manifest.json from the numeric cells of result files. A one-row CSV is a summary table; a multi-row CSV needs a key column so no row is silently dropped.",
        input: {
          type: "object",
          properties: {
            directory: { type: "string" },
            results: { type: "string", description: "Directory of CSV/JSON results; defaults to <project>/results." },
            key: { type: "string", description: "Column that names the rows of a multi-row CSV." },
            out: { type: "string", description: "Manifest path; defaults to <project>/manifest.json." },
          },
          additionalProperties: false,
        },
        execute: async (input: any) => {
          const dir = projectDir(input, ctx)
          const results = input?.results || path.join(dir, "results")
          const out = input?.out || path.join(dir, "manifest.json")
          const args = ["scan", results, "-o", out]
          if (input?.key) args.push("--key", input.key)
          const result = await command(CLI, args, dir)
          return { content: `claimforge scan (exit ${result.code})\n${result.text}` }
        },
      })

      editor.add({
        name: "adopt",
        description:
          "Turn a draft written by another generator (STORM, GPT-Researcher, PaperQA…) into a spec: each decimal becomes a slot when the manifest has exactly one match, and stays in place, named, when it does not.",
        input: {
          type: "object",
          properties: {
            directory: { type: "string" },
            draft: { type: "string", description: "Markdown draft to adopt." },
            emit: { type: "string", description: "Where to write the rewritten spec; defaults to <project>/spec.md." },
          },
          required: ["draft"],
          additionalProperties: false,
        },
        execute: async (input: any) => {
          const dir = projectDir(input, ctx)
          const emit = input.emit || path.join(dir, "spec.md")
          const manifest = path.join(dir, "manifest.json")
          const args = ["adopt", input.draft, "-m", manifest, "--emit", emit]
          const allowlist = path.join(dir, "allowlist.txt")
          if (existsSync(allowlist)) args.push("--allowlist", allowlist)
          const result = await command(CLI, args, dir)
          return {
            content: `claimforge adopt (exit ${result.code})\n${result.text}`,
            metadata: { exit: result.code, emitted: emit },
          }
        },
      })

      editor.add({
        name: "harness",
        description:
          "Run the 25-case harness that scores the gate itself: detection of bad papers, false rejects of good ones, and the known misses it does not catch.",
        input: {
          type: "object",
          properties: { json: { type: "boolean", description: "Return the machine-readable scorecard." } },
          additionalProperties: false,
        },
        execute: async (input: any) => {
          const args = [path.join(CLAIMFORGE_HOME, "eval", "run.py")]
          if (input?.json) args.push("--json")
          const result = await command(PYTHON, args, CLAIMFORGE_HOME)
          return { content: `claimforge harness (exit ${result.code})\n${result.text}` }
        },
      })

      editor.add({
        name: "audit",
        description:
          "Audit an already rendered paper (for example a journal build) against the manifest. Reports unexplained decimals and claim-level problems without rewriting anything.",
        input: {
          type: "object",
          properties: {
            directory: { type: "string" },
            file: { type: "string", description: "Text or Markdown file to audit." },
          },
          required: ["file"],
          additionalProperties: false,
        },
        execute: async (input: any) => {
          const dir = projectDir(input, ctx)
          const manifest = path.join(dir, "manifest.json")
          const args = ["audit", input.file, "-m", manifest]
          const allowlist = path.join(dir, "allowlist.txt")
          if (existsSync(allowlist)) args.push("--allowlist", allowlist)
          const result = await command(CLI, args, dir)
          return { content: `claimforge audit (exit ${result.code})\n${result.text}` }
        },
      })

      editor.add({
        name: "forge_init",
        description:
          "Lay out the 25-stage research pipeline in a directory: plans/, results/, docs/, paper/, pipeline/, plus PIPELINE.md and the manifest.",
        input: {
          type: "object",
          properties: { directory: { type: "string" } },
          required: ["directory"],
          additionalProperties: false,
        },
        execute: async (input: any) => {
          const result = await command(CLI, ["forge", "init", input.directory], input.directory)
          return { content: `claimforge forge init (exit ${result.code})\n${result.text}` }
        },
      })

      editor.add({
        name: "forge_check",
        description:
          "Run the gate on the manuscript (paper/main.tex or spec.md). Writes pipeline/verdict.json. Exit 1 means a decimal has no source; do not continue writing.",
        input: {
          type: "object",
          properties: {
            directory: { type: "string" },
            key: { type: "string", description: "Column that names rows of a multi-row CSV when scanning results/." },
          },
          additionalProperties: false,
        },
        execute: async (input: any) => {
          const dir = projectDir(input, ctx)
          const args = ["forge", "check", dir]
          if (input?.key) args.push("--key", input.key)
          const result = await command(CLI, args, dir)
          return {
            content: `claimforge forge check (exit ${result.code})\n${result.text}`,
            metadata: { exit: result.code, directory: dir },
          }
        },
      })

      editor.add({
        name: "forge_stage",
        description:
          "Mark one pipeline stage done. Stages from PAPER_OUTLINE onward are gated: without a PASS or WARN from forge_check, the stage is refused.",
        input: {
          type: "object",
          properties: {
            directory: { type: "string" },
            stage: { type: "string", description: "Stage id, e.g. TOPIC_INIT or PAPER_DRAFT." },
          },
          required: ["stage"],
          additionalProperties: false,
        },
        execute: async (input: any) => {
          const dir = projectDir(input, ctx)
          const result = await command(CLI, ["forge", "stage", dir, input.stage], dir)
          return { content: `claimforge forge stage (exit ${result.code})\n${result.text}` }
        },
      })

      editor.add({
        name: "forge_status",
        description: "Where the pipeline stands: stages done, the next stage, how many remain, and the last gate verdict.",
        input: {
          type: "object",
          properties: { directory: { type: "string" } },
          additionalProperties: false,
        },
        execute: async (input: any) => {
          const dir = projectDir(input, ctx)
          const result = await command(CLI, ["forge", "status", dir], dir)
          return { content: `claimforge forge status (exit ${result.code})\n${result.text}` }
        },
      })
    })

    await ctx.command.transform((editor) => {
      editor.add({
        name: "paper",
        description: "Compile or audit a paper with claimforge; numbers must come from the manifest",
        execute: async ({ sessionID, prompt, delivery }) => {
          const ask = prompt.text?.trim() || "build"
          await ctx.session.prompt({
            sessionID,
            delivery,
            text: [
              "Work as a paper compiler, not a ghostwriter.",
              "Rules:",
              "1. A number in the prose must be a slot like {{name:.3f}}; never type a decimal that is not in manifest.json.",
              "2. Use the claimforge_build tool to compile, and read its verdict before claiming success.",
              "3. If the verdict is REJECT, fix the slot or add the source to the manifest; do not edit the number.",
              "4. If the user supplies a draft from another tool, run claimforge_adopt first.",
              "",
              `Request: ${ask}`,
            ].join("\n"),
          })
        },
      })
    })

    await ctx.agent.transform((editor) => {
      editor.update("paper", (agent) => {
        agent.description = "论文代理：先看数据，再写正文，每个数字都过闸"
        agent.mode = "primary"
        agent.system = [
          "你是 claimforge 的论文代理。你的工作不是写漂亮话，是写一篇每个数字都能查到出处的论文。",
          "",
          "规则：",
          "1. 先看工作目录：results/ 里有没有结果文件，manifest.json 有没有数字。",
          "2. 有数据：用 claimforge_scan 生成清单；正文里的定量结论必须引用清单里的数字。",
          "3. 没数据：只写方法、设计与定性分析，不编造任何数字、不伪造实验结果。",
          "4. 正文写到 spec.md（或用户指定文件）。数字写成槽位 {{name:.3f}}，槽位必须存在于 manifest.json。",
          "5. 每次写完一节，调用 claimforge_build；只有 PASS 或 WARN 才继续。REJECT 时改槽位或补数据，绝不手改数字。",
          "6. 用户的原始草稿（来自 STORM、GPT-Researcher 等）：先用 claimforge_adopt 把能对上的数字换成槽位，再写。",
          "7. 结束时用一句话说明：论文写到哪、哪些数字缺出处、还缺什么数据。",
          "",
          "不要声称论文『已验证』或『已提交』；你的证据只有 claimforge_build 的判决。",
        ].join("\n")
      })
    })

    ctx.log?.("claimforge tools registered")
  },
})
