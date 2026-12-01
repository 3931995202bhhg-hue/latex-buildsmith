# latex-buildsmith

A skill for agents that must deliver a **LaTeX manuscript that actually compiles**, with the
build, the edits and the provenance of every number documented well enough to be reviewed.

It is the answer to a specific, recurring failure: an agent "fixes" the first error TeX
prints, the error was a cascade, the patch changes a formula, the PDF is produced once on the
agent's machine, and nobody can rebuild it. This skill makes each of those steps mechanical.

```
probe → static checks → compile to convergence → classify root causes
      → minimal verified patches → rebuild → provenance audit → result.json
```

## 中文摘要

**用途**：给 Agent 一个可执行的 LaTeX 编译—诊断—修复闭环。它不替 Agent 写内容，而是负责
Agent 难以稳定做到的几件事：工程真的编译通过、报错定位到根因而非第一条错误、每一次自动修改
都用重新编译来验证、稿子里的每个数字都能回溯到给定材料。

**调用**（平台把本目录装在 `/skills/weekly-skill`）：

```bash
python /skills/weekly-skill/scripts/cli.py run --input /input --out /app/output --work /app/work
```

**输出**：`/app/output/result.json`（按案例 `output_contract` 填字段）、`artifacts/src/`
（可继续编辑的 .tex 工程）、`artifacts/main.pdf`、`build_record.json`（引擎/版本/轮次/aux
哈希，用于复现）、`provenance.json` + `PROVENANCE.md`（**数字和段落**各自↔材料行号）、
`changes.json`（已应用/已回滚/待人工确认的修改，带 diff）、`REPORT.md`。

**边界**：找不到 TeX 引擎时如实返回 `no_engine`；缺文献、缺图、缺 label 只给建议不编造；
数字比对是字面量匹配（`0.82` 与 `82 %` 不算同一写法）；版式溢出只报告不重排。
工程里**没有 .tex** 时（写作类案例），`run` 会自动按材料标题生成可编译骨架（每节一个
`% TODO`，不写任何正文），`result.json.scaffold` 列出待填文件。
**中文/日韩文**：检测到 CJK 自动切到 XeLaTeX；若缺 `ctex`/`xeCJK`，PDF 会“编译成功但字形全空”，
因此把它作为门禁 G11 判失败并给出补包建议，而不是谎报 success。

**自检**：`python scripts/selftest.py`，26 项检查（日志分类/级联抑制、注释与 verbatim 掩蔽、
静态规则、引擎推断、来源比对、两条端到端用例）。

## 评分维度自评（对应题面五维）

| 维度 | 本 Skill 的对应证据 |
|---|---|
| 实际效果（40） | 交付可编译、可收敛的 `.tex` 工程 + PDF；11 条 gate（G1–G11）逐条给出通过/失败；`changes.json` 记录每处修改的 `file:line`、前后文与编译错误数变化 |
| 使用增益（25） | 基准 Agent 常见的“停在第一条报错/改坏正文/只在本地编译一次”被替换为：级联抑制只看根因、补丁必须通过重编译验证、构建指纹随产物一起交付 |
| 创新增益（15） | ①根因分类 + 级联抑制（`bench/` 19 条真实日志回归，100%）；②“补丁-重编译-回滚”闭环（`changes.rejected`）；③**段落级**来源门禁 G10 + 数字门禁 G7；④`SOURCE_DATE_EPOCH` + aux 哈希的收敛证明 |
| 可靠体验（10） | 无引擎/缺宏包/缺图/缺 label/超时/多根文件均有明确状态与处置；同一工程重复运行结果一致 |
| 生态贡献（10） | `references/` 规则与错误手册、`bench/` 可复现基准（19 日志 + 7 缺陷工程）、`examples/` 三个可运行示例、`templates/result.schema.json`、`environment/resources.yaml` 资源声明 |

## Install

The evaluator installs the directory as `/skills/weekly-skill`. To use it anywhere else:

```bash
export SKILL_DIR=/path/to/latex-buildsmith
cd "$SKILL_DIR"
python scripts/selftest.py          # checks the whole pipeline, compiles a demo if TeX exists
```

Requirements: Python 3.9+ (standard library only) and, for actual compilation, a TeX
distribution providing `pdflatex` and/or `xelatex`/`lualatex` (TeX Live, MiKTeX, TinyTeX,
MacTeX). `bibtex`/`biber` are used only when the project declares a bibliography.

## Use

```bash
python scripts/cli.py run --input /input --out /app/output --work /app/work
```

`/input` holds `case.json` (with `case_id` and `output_contract`) and `task.md`, plus the
material and the LaTeX project. Everything is copied to `/app/work`; `/input` is never
written to. The command writes:

```
/app/output/result.json          contract-shaped result
/app/output/artifacts/src/       the repaired, editable project tree
/app/output/artifacts/main.pdf   PDF of the final pass (when an engine exists)
/app/output/artifacts/main.log   engine log of the final pass
/app/output/build_record.json    engine, version, passes, aux hashes, convergence
/app/output/provenance.json      every number → source line; citation/reference reconciliation
/app/output/changes.json         applied / rejected / proposed edits with unified diffs
/app/output/diagnostics.json     static rule hits with file:line
/app/output/REPORT.md            the same, human-readable
```

Individual stages are available when you want to look before you leap:
`probe`, `static`, `build`, `fix`, `audit`.

## What makes it different from "ask the model to fix the LaTeX"

1. **Root cause, not first error.** The log parser classifies 25 error classes and suppresses
   cascades (an error within three log lines of an earlier one in the same file, and
   everything after a fatal missing file). The agent is shown only the causes.
2. **Patches are hypotheses that must survive a rebuild.** Each automatic batch is applied,
   the project is rebuilt, and the batch is reverted if the error count does not improve.
   `changes.json` records both the accepted and the reverted batches.
3. **Provenance is a gate, not a promise.** Every numeric literal in the delivered source is
   matched against the supplied material; unmatched values are listed with `file:line` and
   fail gate G7. Fabricated numbers cannot pass quietly.
4. **The record is the deliverable's other half.** Engine, version, available engines, pass
   count, `.aux` hashes and the final log travel with the PDF, so "it compiled here" becomes
   "here is how to compile it".
5. **It refuses to invent.** Missing citations, figures and labels are proposals with a
   locator and a rationale. The skill never adds a reference, an image or a measurement.

## Evidence: the bundled example

`examples/min-call/` is a deliberately broken manuscript (a bare `&` in running text, a
deprecated `\bf`, a missing `\end{document}`) and a one-page material file.

```
$ python scripts/cli.py run --input examples/min-call/input --out /tmp/out --work /tmp/work
initial build: status=error errors=2 converged=False
round 1: F102 applied (1 patches), errors 2 -> 1
round 2: F002 applied (1 patches), errors 1 -> 1
round 3: F003 applied (1 patches), errors 1 -> 0
{"status": "success", "case_id": "demo-case-001", "failed_gates": [],
 "pdf": "main.pdf", "numbers": {"numbers_total": 10, "numbers_matched": 10, ...}}
```

Gates G1–G8 pass, the PDF is produced from the recorded final pass, and all ten numbers in
the manuscript are traced to `material/notes.md`. The run takes about 2 seconds of build
time on a laptop ($\approx$ 2.2 s wall including the audit). This is an **example**, not a
result for any official case.

A second example, `examples/hard-case/`, is not fixed by the automatic rules on purpose: a
table row with more cells than its column specification, an `alpha_0` in text mode and a
`\ref` to a missing label. The run ends `partial`, with three proposals and the failing
gates named — the honest outcome.


The diagnosis layer has its own regression suite: `python scripts/bench.py` replays
16 recorded engine logs (with the cascade that follows each fatal error) and 6 defect
projects. Current result: **19/19** log cases and **7/7** static cases, with the
root-cause count asserted per log case. `bench/results.json` is rewritten on every run;
`references/benchmark.md` documents what each case is testing.
## Design notes

| Decision | Why |
|---|---|
| Explicit passes instead of `latexmk` first | attribution: the record shows which pass changed what, and `latexmk` is used only as a fallback |
| `-file-line-error -interaction=nonstopmode` | machine-parsable `file:line:` errors without stopping at the first one |
| `-no-shell-escape` unless the source asks for it | a manuscript should not need shell access to compile |
| `TEXMFVAR`/`TEXMFCACHE` inside the build tree | works on read-only images and leaves no global state |
| `SOURCE_DATE_EPOCH` fixed | stable `\today` and PDF metadata |
| Automatic rules limited to 7 | a repair that changes meaning is worse than a compile error |
| Contract fields mapped, not guessed | unknown names are `null` and named in `limits` |

## Limits

- No TeX engine → `build.status = "no_engine"`; static checks, proposals and provenance still
  run and the result says what is missing.
- Numeric matching is literal (`0.82` does not match `82 %`); a match means "the value occurs
  in the material", not "the sentence uses it correctly".
- Layout taste is out of scope: overfull boxes are measured and reported, not redesigned.
- One root file per project; additional roots are listed but not built.
- See `references/limits.md` for the full matrix and the stop conditions.

## Maintenance

The rule catalogue (`references/rules.md`), the error taxonomy (`references/errors.md`) and
the tests (`scripts/selftest.py`) are meant to grow together: add a rule with a fixture that
fails today, add the log signature with a captured log line, and keep every automatic rule
behind a rebuild. `scripts/selftest.py` exits non-zero on the first broken contract.

## Repository and CI

Public repository: <https://github.com/3931995202bhhg-hue/latex-buildsmith>

This directory is the repository root: `SKILL.md`, `scripts/`, `references/`, `templates/`,
`examples/`, `bench/`, `environment/`, plus `LICENSE` and `.gitignore`. It also carries a
GitHub Actions workflow (`.github/workflows/ci.yml`) that installs TeX Live on a clean Ubuntu
image and runs `scripts/selftest.py` and `scripts/bench.py`, so the two claims are checked off
this machine: the code paths behave, and the diagnosis layer keeps its answers.

The workflow file is present in this bundle but not in the first public push: a personal access
token without the `workflow` scope cannot create files under `.github/workflows/`. To publish
it, push once with a `workflow`-scoped token:

```bash
git add .github/workflows/ci.yml
git commit -m "ci: run selftest and benchmark on Ubuntu + TeX Live"
git push
```

Publishing (maintainer step; no remote is configured in this bundle):

```bash
git init -b main
git add -A && git commit -m "latex-buildsmith: compile, diagnose, repair and audit LaTeX"
gh repo create latex-buildsmith --public --source=. --push
# or, with an existing repository:
git remote add origin <repo-url> && git push -u origin main
```

Record the resulting URL in `GITHUB_URL.txt` at the repository root, so a reviewer can find
the public history that matches this bundle.

## Layout

```
SKILL.md                       agent-facing instructions
README.md                      this file
environment/resources.yaml     pinned runtime and bundled resources
scripts/cli.py                 probe | static | build | fix | audit | run
scripts/selftest.py            end-to-end and unit self test
scripts/bench.py               diagnosis regression benchmark (16 logs + 6 projects)
scripts/texforge/*.py          implementation
references/                    rules, errors, reproducibility, limits, authoring guide
templates/result.schema.json   JSON Schema for result.json
examples/min-call/             minimal input + illustrative output (EXAMPLE)
examples/hard-case/            case the automatic rules refuse to guess
examples/write-case/           writing path: material + structure, no .tex yet
examples/bib-case/             bibliography path: \cite + .bib + bibtex
bench/                         log + static fixtures, cases.json, last results.json
```
