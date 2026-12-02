---
name: latex-source-build
description: "Revise, repair, template-adapt, and reproducibly compile scientific LaTeX projects while preserving source-supported facts. Use for editable .tex deliverables, equations, tables, cross-references, BibTeX/Biber, template migration, or LaTeX compilation errors. Do not use for general academic writing with no LaTeX source or build task."
---

# LaTeX source revision and verified build

Deliver an editable, source-faithful LaTeX project and evidence for what was actually built. Prefer minimal, reviewable changes over a rewrite.

## 1. Establish the contract and preserve the input

1. Read `/input/case.json`, `/input/task.md`, and every referenced scientific/source file that bears on the request. Resolve actual paths; do not infer content from filenames or domain labels. Preserve the original `case_id` and every original `output_contract` field and type.
2. Work under `/app/work`; never modify `/input`. Inventory the main `.tex`, class/style files, subfiles, bibliography, graphics, fonts, required engine, template version, and requested output. If several entry points exist, use the task/template evidence and record the choice.
3. Create a fact-and-requirement map: each requested edit and externally stated fact, number, term, equation, table value, caption, or citation maps to a source path plus page, section, or line where available. Mark conflicts and missing evidence explicitly; never fill them from domain convention.
4. Save a usable editable checkpoint under `/app/output` early, then improve it incrementally. Keep the required source dependencies beside it so the delivered project can be edited and rebuilt.

## 2. Make source-faithful edits

- Preserve the specified class, template structure, engine, scientific meaning, and existing valid notation. Complete required template fields only from evidence; leave a visible, specific confirmation item when evidence is absent.
- Keep equations algebraically equivalent unless a correction is requested and supported. Check symbols, indices, alignment, numbering, units, and references against surrounding prose.
- Preserve table values and headings. Fix column widths, alignment, spanning cells, and float placement without clipping or hiding a wide table behind an unreadable global scale.
- Use real labels and bibliography keys. Reconcile `\ref`/`\eqref`/`\cref`, `\cite`, `.bib` entries, and the required bibliography style; never invent a reference, DOI, or metadata.
- Record each substantive change as file/location, before, after, reason, and supporting source. Do not silently discard conflicting or unfavorable source material.

## 3. Audit and compile the actual delivery

1. Read the platform-provided `environment/resources.yaml` and use its declared compiler, PDF, font, and runtime paths. Check the actual executables. Select `python3` or `python` by availability for the optional audit script.
2. Run a static audit when it can catch relevant defects:

   ```bash
   python3 /skills/weekly-skill/scripts/latex_audit.py --root /app/output/PROJECT --main MAIN.tex --output /app/work/latex-audit.json
   ```

   Resolve the script from the installed Skill directory if it differs. Audit findings require source inspection; a static `pass` is not a compile claim. Exit 2 means audit findings, not tool failure.
3. For a standard single-main-document build, run the explicit build orchestrator with the actual engine and bibliography choice from the audited project and `resources.yaml`:

   ```bash
   python3 /skills/weekly-skill/scripts/latex_build.py --root /app/output/PROJECT --main MAIN.tex --build-dir /app/work/latex-build --report /app/work/latex-build-report.json --pdf /app/output/PROJECT.pdf --engine /actual/path/pdflatex --bibliography none
   ```

   Replace `none` with `bibtex` or `biber` only when the active project requires it, and supply `--bib-tool /actual/path/TOOL`. The orchestrator creates a fresh run subdirectory, quarantines any previous destination PDF, provisions nested output directories, retains console and TeX logs, runs the bibliography tool after the first successful TeX pass, and repeats TeX until stable or the pass limit. Exit 0 requires a newly produced PDF, unchanged source files/symlink targets, and no unresolved reference/citation or rerun request; publication occurs only after these checks. Exit 2 denotes source/build/unresolved findings; exit 1 denotes invocation, unavailable-tool, I/O, timeout, or other runtime failure. Inspect the JSON report and retained logs.
4. For multi-AUX bibliography workflows, nonstandard build managers, or a task requiring `latexmk`, use the appropriate actual commands instead of forcing the explicit orchestrator. Honor the requested engine and bibliography tool; keep auxiliary/build files under `/app/work`. Use `-file-line-error -interaction=nonstopmode -halt-on-error` or engine equivalents and retain every pass log.
5. Diagnose from the earliest causal error, using file and line context; then inspect later errors for independent root causes rather than treating the cascade as separate defects. Distinguish syntax, missing input/class/package, bibliography, encoding, font, permission, timeout, and template-constraint failures. Rebuild in a fresh run directory after each coherent fix group.
6. Do not claim success after merely suppressing errors, changing the required template/engine, skipping bibliography, reusing a stale PDF, or removing unresolved content. If a package/font/class is unavailable, use only a task-compatible declared fallback; otherwise preserve the editable source, logs, and a specific `partial` result.
7. On a successful build, inspect the final log for undefined references/citations, rerun requests, missing characters, and layout warnings relevant to the task. Render the final PDF and inspect representative pages for clipping, overflow, malformed mathematics, empty fields, and incorrect reference markers. A PDF alone never substitutes for editable source.

## 4. Deliver and report honestly

Write `/app/output/result.json` and the requested project artifacts. Keep every original contract field unchanged in name and type; add these fields when absent:

- `case_id`: exact input identifier;
- `status`: `success` only when all requested edits and required build checks pass, `partial` for a usable artifact with named unresolved limits, or `failed` when no usable artifact can be produced;
- `artifacts`: relative paths and roles of editable source, dependencies, PDF/previews when produced, and logs;
- `sources`: source path, precise locator, and the claim or edit each source supports;
- `changes`: substantive before/after edits and reasons;
- `build`: actual engine, template/class, bibliography tool, commands, pass count, exit states, final log path, and relevant warnings; use `null` or an explicit reason for unavailable observations;
- `uncertainty`: concrete material gaps, conflicts, unverified items, and required human confirmation.

Also retain a concise rebuild record with source hashes, actual commands, working directory, pass order, runtime/tool versions discovered from the environment, and remaining limitations. Do not invent versions or benchmark results. Before finishing, verify contract fields/types, source-to-fact mapping, dependency completeness, final artifact paths, and that the recorded build corresponds to the delivered source. Material missing, inability to judge, and execution failure must remain distinct.

See `references/usage.md` for invocation, dependencies, output semantics, limitations, self-checks, and a synthetic minimal example.
