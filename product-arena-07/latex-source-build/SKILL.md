---
name: latex-source-build
description: "Create, revise, repair, structure-convert, template-adapt, and reproducibly compile scientific LaTeX projects while preserving source-supported facts. Use for editable .tex deliverables from papers/PDF/notes, equations, tables, cross-references, BibTeX/Biber, template migration, or compilation errors. Do not use for general academic writing with no LaTeX source or build task."
---

# Scientific LaTeX creation, revision, and verified delivery

Deliver the complete requested editable LaTeX result, not a plan, outline, PDF-only surrogate, or uncompilable fragment. Use minimal reviewable changes when editing an existing project; when the task requests generation, produce the full required document and supporting files. Every scientific statement must be derived from the actual supplied material.

## 1. Decode the task and establish evidence

1. Read `/input/case.json`, `/input/task.md`, and every referenced scientific/source file that bears on the request. Resolve actual paths and inspect content; do not infer content from filenames or domain labels. For a PDF, use the declared text, rendering, and OCR tools as appropriate—the actual PDF is the evidence, not a presumed answer layer.
2. Preserve the exact original `case_id` and every original `output_contract` field and type. Before writing content, enumerate the requested operation, output filenames/formats, audience, language, length, section structure, template, and mandatory fields. Identify whether the task is generation from materials, revision, proofreading, template migration, structured conversion, compilation repair, or a combination.
3. Create a requirement-and-evidence map under `/app/work`. Map each requested element and every externally stated fact, number, term, equation, table value, caption, and citation to a real source path plus page, section, or line where available. Mark conflicts and missing evidence explicitly; never fill gaps from domain convention.
4. If a source project exists, inventory its main `.tex`, class/style files, subfiles, bibliography, graphics, fonts, engine, and template version. Use task/template evidence to choose among multiple entry points and record the choice. Work under `/app/work`; never modify `/input`.

## 2. Save a usable checkpoint before optimizing

1. For an existing project, copy the complete editable project and required dependencies to `/app/output/PROJECT`. For generation without a usable source project, create `/app/output/PROJECT/main.tex` and the necessary bibliography/assets using the required class or a minimal task-compatible class. Do not spend the budget only on analysis.
2. Save an initial compilable-or-honestly-partial checkpoint as early as possible. Write `/app/output/result.json` with the original contract fields/types, exact `case_id`, `status="partial"`, at least one usable artifact, and a specific nonempty `uncertainty` list. Improve this checkpoint incrementally rather than replacing it with a late, untested rewrite.
3. Keep a short task checklist with each requested output and its verification state. Prioritize required scientific content and editable artifacts over optional polish.

## 3. Execute the requested operation completely

- **Generation or structured conversion:** produce every required section, equation, table, caption, reference, and template field from the material. A title and outline alone are incomplete. Do not let the minimal-change rule suppress required new content.
- **Revision or proofreading:** preserve valid structure and notation, make targeted corrections, and retain conflicting or unfavorable source material unless the task explicitly requires a supported change.
- **Template migration:** preserve the specified class, layout constraints, engine, and mandatory fields. Migrate the actual content rather than wrapping an old PDF or screenshot in a new template.
- **Compilation repair:** diagnose root causes while preserving scientific meaning; do not delete difficult equations, citations, tables, or required content merely to make an error disappear.
- Keep equations algebraically equivalent unless a correction is requested and supported. Check symbols, indices, alignment, numbering, units, and references against surrounding prose. Preserve table values and headings; fix widths, alignment, spanning cells, and float placement without clipping or unreadable global scaling.
- Use real labels and bibliography keys. Reconcile `\ref`/`\eqref`/`\cref`, `\cite`, `.bib` entries, and the required bibliography style. Never invent a reference, DOI, metadata, result, or source fact.
- Record each substantive change as file/location, before, after, reason, and supporting source. For newly generated content, use `before=null` and identify the source-derived addition. Leave a visible, specific confirmation item when evidence is absent.

## 4. Statically audit and actually compile the delivered source

1. Read `environment/resources.yaml` and use its declared compiler, bibliography, PDF, font, and runtime paths. Check actual executables. Select `python3` or `python` by availability and resolve scripts from `/skills/weekly-skill` or the actual installed Skill directory.
2. Run the static audit on the actual output project:

   ```bash
   python3 /skills/weekly-skill/scripts/latex_audit.py --root /app/output/PROJECT --main MAIN.tex --output /app/work/latex-audit.json
   ```

   Inspect findings in context. A static `pass` is not compilation. Exit 2 means audit findings; exit 1 means invocation/I/O failure.
3. For a standard single-main-document build, use the explicit build orchestrator:

   ```bash
   python3 /skills/weekly-skill/scripts/latex_build.py --root /app/output/PROJECT --main MAIN.tex --build-dir /app/work/latex-build --report /app/work/latex-build-report.json --pdf /app/output/PROJECT.pdf --engine /actual/path/pdflatex --bibliography none
   ```

   Replace `none` with `bibtex` or `biber` only when the active project requires it and supply `--bib-tool /actual/path/TOOL`. The orchestrator uses a fresh run subdirectory, quarantines any old destination PDF, provisions nested output directories, retains console/TeX logs, runs bibliography after the first successful TeX pass, and repeats TeX until stable or the pass limit. Exit 0 requires a new PDF, unchanged source files/symlink targets, and no unresolved reference/citation or rerun request; publication occurs only after these checks. Exit 2 denotes source/build/unresolved findings; exit 1 denotes invocation, unavailable tool, I/O, timeout, or runtime failure.
4. For multi-AUX bibliography, nonstandard managers, or a required `latexmk` workflow, use appropriate actual commands instead of forcing the orchestrator. Keep build state under `/app/work`, use file-line errors, nonstop interaction and halt-on-error equivalents, and retain every pass log.
5. Diagnose from the earliest causal error with file/line context, then inspect later errors for independent causes. Distinguish syntax, missing input/class/package, bibliography, encoding, font, permission, timeout, and template constraints. Rebuild in a fresh run directory after each coherent fix group. Never claim success by suppressing errors, changing the required template/engine, skipping bibliography, reusing stale output, or deleting unresolved content.

## 5. Inspect the actual PDF and previews

After a successful build, run the declared PDF tools:

```bash
python3 /skills/weekly-skill/scripts/pdf_inspect.py --pdf /app/output/PROJECT.pdf --output-dir /app/output/previews --report /app/work/pdf-inspection.json --pdftotext /actual/path/pdftotext --pdftoppm /actual/path/pdftoppm
```

The tool records the PDF hash/page count, extracts text, and marks first/middle/last pages for review. When optional `pdfinfo` is declared, add `--pdfinfo /actual/path/pdfinfo` to render only those pages; otherwise the tool uses `pdftoppm` to render all pages and derive the page count. It surfaces tool diagnostics and suspicious markers. `ready_for_visual_review` is not a visual-quality claim. Inspect the listed PNGs for clipping, overflow, malformed mathematics, empty fields, incorrect reference markers, font problems, and template compliance. Fix material defects and rebuild/reinspect. Copy the final build report, PDF-inspection report, and task-relevant logs to `/app/output/evidence` before listing them as artifacts; retain original pass logs under `/app/work`. Include current preview paths in `result.json`; never substitute a PDF or screenshot for editable source.

## 6. Deliver the contract and verify it mechanically

Write `/app/output/result.json` and every requested artifact. Preserve original contract names/types; add these fields when absent:

- `case_id`: exact input identifier;
- `status`: `success` only when all requested edits/content and required build/visual checks pass, `partial` for a usable artifact with named unresolved limits, or `failed` when no usable artifact can be produced;
- `artifacts`: output-root-relative paths and roles for editable source, dependencies, PDF/previews, and retained reports/logs;
- `sources`: existing source path, nonempty precise locator, and the specific claim or edit supported;
- `changes`: substantive before/after edits, reasons, and sources; generated content uses `before=null`;
- `build`: actual engine, template/class, bibliography tool, commands, pass count, exit states, final log/report paths, versions actually observed, and warnings; use `null` with a reason for unavailable observations;
- `uncertainty`: concrete material gaps, conflicts, unverified items, and required human confirmation.

Run the final contract audit:

```bash
python3 /skills/weekly-skill/scripts/contract_audit.py --case /input/case.json --result /app/output/result.json --output-root /app/output --report /app/work/contract-audit.json
```

Exit 2 indicates missing/mistyped contract fields, invalid status semantics, missing sources, or absent/escaping/empty artifacts; exit 1 indicates an audit I/O failure. Fix every error and rerun. Review every warning manually, especially unrecognized contract types or external sources. The tool checks structure, not scientific correctness or visual quality.

Before finishing, confirm source-to-fact mapping, requested content coverage, dependency completeness, artifact existence, final PDF/source correspondence, and the actual build/rebuild record. Material missing, inability to judge, and execution failure remain distinct. If the 900-second budget approaches, preserve the best honest editable checkpoint and explicit limitations rather than ending with only a plan.

See `references/usage.md` for full interfaces, dependencies, output semantics, limitations, self-checks, and a synthetic example.
