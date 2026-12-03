# Use, method, and synthetic example

## Purpose and trigger boundary

`latex-source-build` is for scientific LaTeX generation from actual materials, source editing, template adaptation, reference/equation/table repair, structured conversion, and compilation diagnosis when an editable project and a verifiable build are required. It is not intended for general prose writing, a PDF-only summary, or a document format with no LaTeX/build component.

The unit of work is one task/case. Required inputs are the task, source materials, and—when supplied—the existing LaTeX project and template. The output is a complete editable project, a structured result, source/change records, actual build evidence, and PDF/previews when compilation succeeds. Existing-source edits should be minimal; generation tasks must produce all requested content rather than only an outline.

## Runtime and dependencies

- Read the task's `case.json`, `task.md`, and `output_contract`; in the competition runtime these originate under `/input`.
- Keep inputs unchanged, use `/app/work` for temporary/build state, and place final source plus `/app/output/result.json` under `/app/output`.
- Read the platform-provided `environment/resources.yaml`; use its declared TeX compiler, bibliography tool, PDF renderer, fonts, and pinned runtime paths. Do not assume that a locally installed compiler has the same version.
- `scripts/case_bootstrap.py` uses only the Python standard library. It stages the actual input tree without modifying it, preserves the original contract in a work plan, hashes copied files, and ranks structural TeX entry candidates. It does not generate scientific content or `result.json`.
- `scripts/latex_audit.py` uses only the Python standard library. Invoke it with the available `python3` or `python`; it performs static checks only and needs no network access.
- `scripts/latex_build.py` also uses only the Python standard library, but invokes the actual declared TeX engine and optional BibTeX/Biber executable through subprocesses. It does not contain or emulate a TeX engine. It writes a fresh run directory, pass-specific console logs, a JSON build report, and a final PDF only after actual subprocess success and stability checks.
- `scripts/pdf_inspect.py` uses only the Python standard library and invokes the actual declared `pdftotext` and `pdftoppm` executables; `pdfinfo` is optional. It extracts text and renders pages but deliberately leaves visual judgment to the Agent.
- `scripts/contract_audit.py` uses only the Python standard library. It checks the original contract fields/types, exact `case_id`, status semantics, source evidence records, and output artifact paths. It does not judge scientific correctness.
- A TeX engine and, when used by the project, BibTeX/Biber are required for an actual successful build. The declared PDF tools are required for automated text/raster inspection. If any is absent, deliver the editable partial result and record the missing capability rather than simulating it.

## Calling sequence

1. Run `case_bootstrap.py`, read its plan and actual materials, and verify the structural main-file choice.
2. Classify the operation and enumerate exact deliverables and all original contract fields/types.
3. Complete required scientific content or minimal supported edits; save an early editable checkpoint and honest partial result.
4. Run the static audit, inspect findings in context, and fix confirmed defects.
5. Build the exact output project with the required engine and bibliography sequence. Use `latex_build.py` for standard projects or a task-compatible `latexmk`/multi-AUX sequence when required.
6. When declared PDF tools are available, run `pdf_inspect.py`, inspect actual rendered pages, and rebuild after material fixes.
7. Write `result.json` with all original contract fields/types, exact `case_id`, honest status, artifacts, sources, changes, build observations, and uncertainty.
8. When the actual contract matches its supported representations, use `contract_audit.py` as an additional structural check; otherwise perform the field/type and path checks manually.

## Deterministic case staging

```bash
python3 /skills/weekly-skill/scripts/case_bootstrap.py \
  --input-root /input \
  --case /input/case.json \
  --task /input/task.md \
  --output-root /app/output \
  --plan /app/work/case-plan.json
```

The tool copies the complete input tree to `/app/output/project`, records SHA-256/bytes for every copied file, retains the original `output_contract` in the plan, and ranks `.tex` entry candidates using document structure and task-referenced filenames. It never writes into `/input`, refuses input symlinks requiring manual resolution and a pre-existing project symlink, and refuses to overwrite a nonempty project. Exit 0 means staging/plan creation completed, even when the plan says generation is required; exit 1 means invocation, input, I/O, or safety failure.

The main choice is a heuristic aid, not proof. Read the plan warnings and verify the selected entry against the task/template. The bootstrap deliberately creates neither `main.tex` nor `result.json` for a material-only case; the Agent must derive those from the evidence.

From the installed competition location, the static-audit interface is:

```bash
python3 /skills/weekly-skill/scripts/latex_audit.py \
  --root /app/output/PROJECT \
  --main MAIN.tex \
  --output /app/work/latex-audit.json
```

Arguments are explicit: `--root` is the delivered project directory, `--main` is its entry point, and `--output` is the JSON audit report. Exit codes are 0 for a completed audit with no error-level finding, 2 for completed analysis with error-level findings, and 1 for invocation/I/O failure. Warnings alone do not produce exit 2. Always inspect the JSON; never equate exit 0 with compilation success.

## Explicit build interface

The standard build interface is:

```bash
python3 /skills/weekly-skill/scripts/latex_build.py \
  --root /app/output/PROJECT \
  --main MAIN.tex \
  --build-dir /app/work/latex-build \
  --report /app/work/latex-build-report.json \
  --pdf /app/output/PROJECT.pdf \
  --engine /actual/path/pdflatex \
  --bibliography none
```

Use the actual executable from `resources.yaml`, not the illustrative engine path. Select exactly one of `--bibliography none`, `--bibliography bibtex`, or `--bibliography biber` from the active source and template; the tool deliberately does not guess from commented or unused files. For BibTeX/Biber, add `--bib-tool /actual/path/TOOL`. Optional `--max-passes` defaults to 5 and `--timeout` sets the per-command limit in seconds. Repeat `--engine-arg` only for task-required engine options.

Each invocation creates a new random run subdirectory below `--build-dir`, mirrors source subdirectories relative to the main file for nested `\include` auxiliary files, and never reuses a previous PDF or log as current evidence. If the destination PDF already exists, it is moved into the fresh run directory with its prior hash recorded, so a failed rebuild cannot leave a stale deliverable at the formal output path. Publication uses a staged copy and atomic replacement only after command, stability, and source-integrity checks all pass. The build/report paths must be outside the source tree; the PDF destination is also kept outside the source tree to prevent accidental source overwrite. Report and PDF paths must differ. Deliver other files from the run directory as needed, using their actual recorded paths.

Exit 0 means the actual TeX/BibTeX/Biber subprocesses succeeded, a new PDF was produced, references/citations had no detected unresolved or rerun request, and source files and symlink targets remained unchanged. Exit 2 means source, TeX, bibliography, unresolved-reference/citation, stabilization, or source-integrity findings. Exit 1 means invocation, unavailable tool, I/O, timeout, or another runtime failure. The report stores actual commands, working directories, durations, exit states, available version-probe output, log paths, source hashes and changes, and final PDF hash. Timeout handling kills the process group on POSIX; on other platforms only direct-child termination is guaranteed.

The orchestrator automates one main job with at most one BibTeX/Biber invocation. `chapterbib`, `multibib`, multiple independent AUX files, later bibliography rerun requests, and custom build-manager logic require a manual task-specific sequence. Its log parser is diagnostic rather than a complete TeX semantic analyzer; successful subprocesses still require final-log and rendered-PDF inspection.

## Build and diagnosis method

Honor the task/template engine. When available and compatible, `latexmk` can manage the engine and bibliography passes; otherwise run the explicit engine/bibliography sequence with file-line errors, nonstop interaction, and halt-on-error. Keep auxiliary files outside the final source directory when supported. Run enough final passes to resolve labels and citations, and retain logs rather than reporting only the last console line.

Classify the earliest causal failure as source syntax, missing input/class/package, bibliography, encoding, font, permission, timeout, or template constraint. Inspect later errors for independent causes. After each coherent fix group, rebuild the delivered source in a fresh run directory. Missing software state, unreadable material, and insufficient scientific information are different outcomes and must not be collapsed into a generic success message.

A static audit checks common `\input`/`\include`/`\subfile` dependencies, graphics, environment pairing, duplicate labels, static references/citations, common BibTeX/Biber declarations, duplicate bibliography keys, and explicit placeholder markers. Generated keys/paths, nonstandard macros, advanced TeX conditionals, template semantics, mathematical correctness, and visual layout still require Agent inspection or compilation.

## PDF extraction and representative-page inspection

```bash
python3 /skills/weekly-skill/scripts/pdf_inspect.py \
  --pdf /app/output/PROJECT.pdf \
  --output-dir /app/output/previews \
  --report /app/work/pdf-inspection.json \
  --pdftotext /actual/path/pdftotext \
  --pdftoppm /actual/path/pdftoppm
```

The two renderer/text executable arguments are required and must come from the actual declared environment. Optional `--pdfinfo /actual/path/pdfinfo` enables page-count lookup and representative-only rendering; without it, `pdftoppm` renders all pages, verifies contiguous numbering from 1, and marks the first/middle/last pages for Agent inspection. Optional `--dpi` defaults to 120 (allowed 72–300), and `--timeout` defaults to 60 seconds per tool invocation. The tool checks a nonempty PDF, writes layout-preserving extracted text, and records actual commands, exit states, logs, PDF/image hashes, non-fatal tool diagnostics, and suspicious extracted-text markers.

Each invocation uses a fresh `run-*` child below `--output-dir`, so decreasing page counts or switching render modes cannot mix stale PNGs into the new report. For restricted environments, `--run-dir` may name a precreated empty child; a nonempty or out-of-root run directory is rejected rather than cleaned destructively.

Exit 0 means the required tools completed and current nonempty PNGs exist; the report status is `ready_for_visual_review`, not `success`. Exit 1 means a missing tool, invalid PDF/page count, command failure, timeout, or missing output. The Agent must inspect the listed PNGs and resolve material warnings. The script does not judge mathematical correctness, typography, or source fidelity.

## Optional original-contract and artifact audit

```bash
python3 /skills/weekly-skill/scripts/contract_audit.py \
  --case /input/case.json \
  --result /app/output/result.json \
  --output-root /app/output \
  --report /app/work/contract-audit.json
```

The parser supports direct field/type maps, JSON Schema `properties`/`required`, and common `fields` list/map wrappers. Direct map fields are retained by default; JSON Schema optional properties may be absent. Present fields are checked against declared string, number, integer, boolean, array, object, null, and common alias types. Unknown types are warnings requiring manual review. Original contract declarations take precedence over supplemental field defaults.

The audit additionally requires exact `case_id`, a valid honest status, and the supplemental artifacts/sources/changes/uncertainty fields when the original contract does not declare their types. `success` and `partial` require at least one real artifact and at least one source record; `partial` also requires named uncertainty. Artifact paths must be relative to `--output-root`, remain inside it, exist, and be nonempty. Local source paths must exist and have a nonempty locator (error when absent) and specific supported claim/edit; external URLs are flagged for manual verification.

Exit 0 means no structural error, possibly with warnings requiring review. Exit 2 means contract/status/source/artifact errors. Exit 1 means the audit itself could not read or write required files. These checks do not establish scientific accuracy, completeness beyond declared fields, or visual quality.

## Output semantics

- `success`: all requested edits are present, required source dependencies are delivered, and all required build/reference/visual checks actually passed.
- `partial`: a usable editable artifact exists, but a named requirement or verification remains unresolved. Identify the exact limit and affected artifact in a nonempty `uncertainty` field.
- `failed`: no usable editable artifact could be produced; retain logs/evidence explaining the execution failure.

`artifacts` paths are relative to `/app/output` and identify source, dependencies, PDF/previews, and final reports/logs copied under `/app/output/evidence`; raw pass logs may remain under `/app/work`. `sources` gives an existing real path, nonempty page/section/line locator, and the specific claim or edit supported. `changes` records substantive before/after content and reasons. `build` reports observed—not assumed—commands, tools, versions, pass states, and warnings. `uncertainty` contains specific gaps or decisions requiring confirmation. Original case-specific `output_contract` fields always take precedence over these supplemental fields and retain their types.

## Worked synthetic source-to-delivery example

`examples/synthetic_case/` contains a complete, explicitly synthetic task: `task.md`, `notes.md`, `case.json`, `main.tex`, and `result.json`. The notes supply $y_A=20$ and $y_B=26$ arbitrary units; the LaTeX and structured result derive $(26-20)/20\times100\%=30\%$ and map each value/formula to exact source lines. The example demonstrates an editable artifact, source locators, generated-change records, and complete contract fields.

Its status is intentionally `partial` and `build.status=not_run`: no TeX compilation or visual inspection is claimed. Do not copy its values or conclusions into real work. To verify the example itself:

```bash
python3 /skills/weekly-skill/scripts/latex_audit.py \
  --root /skills/weekly-skill/examples/synthetic_case \
  --main main.tex --output /app/work/synthetic-example-audit.json
python3 /skills/weekly-skill/scripts/contract_audit.py \
  --case /skills/weekly-skill/examples/synthetic_case/case.json \
  --result /skills/weekly-skill/examples/synthetic_case/result.json \
  --output-root /skills/weekly-skill/examples/synthetic_case \
  --report /app/work/synthetic-example-contract.json
```

Both are expected to complete with zero errors/warnings for this synthetic fixture. This is not an official case, a prepared answer, or evidence of real compilation.

## Synthetic minimal example

The files `examples/minimal/main.tex` and `examples/minimal/refs.bib` are synthetic documentation inputs, not official cases or scientific evidence. Copy them to a writable directory before auditing or compiling:

```bash
cp -R /skills/weekly-skill/examples/minimal /app/work/latex-example
python3 /skills/weekly-skill/scripts/latex_audit.py \
  --root /app/work/latex-example --main main.tex \
  --output /app/work/example-audit.json
```

Illustrative output from this synthetic input (the audit report also contains explicit limitations):

```json
{
  "audit_kind": "static_latex_project_audit",
  "status": "pass",
  "main": "main.tex",
  "summary": {
    "errors": 0,
    "warnings": 0,
    "tex_files": 1,
    "labels": 2,
    "references": 2,
    "citations": 1,
    "bib_entries": 1,
    "graphics": 0
  },
  "issues": []
}
```

For a compatible pdflatex/BibTeX installation, a manual example build is:

```bash
cd /app/work/latex-example
pdflatex -file-line-error -interaction=nonstopmode -halt-on-error main.tex
bibtex main
pdflatex -file-line-error -interaction=nonstopmode -halt-on-error main.tex
pdflatex -file-line-error -interaction=nonstopmode -halt-on-error main.tex
```

This command sequence is an example, not a claim that every template uses pdflatex or that compilation was performed in the authoring environment.

## Failure handling and self-check

For missing material, state which requested fact/file is absent and deliver only supported edits. For conflicting sources, preserve both locators and request the specific decision. For missing software or permission failures, retain source and logs, identify the failed command/capability, and use `partial` or `failed` according to artifact usability. For unresolved references, do not hide them by deleting citations or labels.

Before delivery, check that the main `.tex` opens the intended template, all dependent files are present, no invented scientific/reference content was added, the final PDF and logs correspond to the delivered source, all original result fields/types are present, and every unresolved item appears in `uncertainty` with an honest status.

Maintenance should keep `SKILL.md`, this interface description, and all five scripts synchronized. After changes, rerun the synthetic positive case, existing/material-only/multiple-main bootstrap cases, a missing-reference/dependency case, an unreadable-or-missing input case, contract type/artifact failures, PDF tool failures, and invocation from an unrelated working directory; test the unpacked submission rather than only the development copy. Build-runner and PDF unit tests use explicitly synthetic subprocess doubles to verify state transitions and failure statuses; they are not real TeX compilation or Poppler rendering evidence. When the actual tools are available, additionally compile minimal no-bibliography, BibTeX/Biber, and nested-include projects and run real PDF extraction/rendering before visual inspection.
