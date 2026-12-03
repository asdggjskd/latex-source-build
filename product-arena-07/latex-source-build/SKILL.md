---
name: latex-source-build
description: "Create, revise, repair, structure-convert, template-adapt, and reproducibly compile scientific LaTeX projects from real source materials. Use for editable .tex deliverables, equations, tables, cross-references, BibTeX/Biber, template migration, or compilation errors. Do not use for general academic writing with no LaTeX source or build task."
---

# Scientific LaTeX task execution

Produce the complete requested editable result from the actual materials. Do not stop at a plan, outline, PDF-only surrogate, or unsupported scientific prose. Preserve an existing valid project with minimal changes; for a generation request, write all required content.

## 1. Stage the actual case

Read `environment/resources.yaml` for declared runtime paths, then run:

```bash
python3 /skills/weekly-skill/scripts/case_bootstrap.py --input-root /input --case /input/case.json --task /input/task.md --output-root /app/output --plan /app/work/case-plan.json
```

This copies the actual inputs to `/app/output/project`, records hashes and the original `output_contract`, and ranks main-file candidates without modifying `/input` or inventing content. Read `/app/work/case-plan.json`, `/input/task.md`, and the actual referenced materials. Confirm the main file from task/template evidence; if no complete project exists, create `main.tex` in the staged project using the required or task-compatible class.

Classify the operation: generation, revision, proofreading, structured conversion, template migration, compilation repair, or a combination. List exact output filenames, formats, language, length, section/template requirements, and mandatory fields. For PDFs, use the declared extraction/rendering/OCR tools; never infer content from filenames.

## 2. Complete the scientific content

Create a concise requirement-and-source map under `/app/work`. Map each requested element and every externally stated fact, number, equation, table value, caption, and citation to a real source path plus page, section, or line. Mark missing or conflicting evidence explicitly; do not fill it from convention or invent references, metadata, or results.

- Generation/structured conversion: complete every requested section, equation, table, caption, reference, and field; an outline is incomplete.
- Revision/proofreading: preserve valid structure and scientific meaning; make targeted supported changes.
- Template migration: retain the required class, engine, layout, and mandatory fields while migrating actual content.
- Compilation repair: fix root causes without deleting difficult content or changing the required template/engine.

Preserve equations and table values unless a correction is requested and supported. Check symbols, indices, units, numbering, label/ref/cite keys, `.bib` entries, graphics, and wide-table layout. Record substantive changes with file/location, before, after, reason, and source; generated content uses `before=null`.

Save a usable editable checkpoint early. Also write an honest early `/app/output/result.json` with exact `case_id`, original contract fields, `status="partial"`, the current artifact, and specific unresolved uncertainty. Do not use fabricated zeroes or empty scientific claims merely to satisfy a type; complete the actual fields as evidence becomes available.

`examples/synthetic_case/` provides a complete synthetic task, notes, editable `main.tex`, original `case.json`, and filled `result.json`. Use it as a structural example of line-level source mapping, derived arithmetic, artifact paths, and honest `partial`/`build=not_run` reporting when the contract shape is similar. Never copy its synthetic values or conclusions into a real case.

## 3. Audit and compile the delivery source

Run the static audit when relevant:

```bash
python3 /skills/weekly-skill/scripts/latex_audit.py --root /app/output/project --main MAIN.tex --output /app/work/latex-audit.json
```

Inspect findings in context; static `pass` is not compilation. For a standard single-main build, run:

```bash
python3 /skills/weekly-skill/scripts/latex_build.py --root /app/output/project --main MAIN.tex --build-dir /app/work/latex-build --report /app/work/latex-build-report.json --pdf /app/output/project.pdf --engine /actual/path/pdflatex --bibliography none
```

Use the actual engine from `resources.yaml`. Replace `none` with `bibtex` or `biber` only when the active project requires it and add `--bib-tool /actual/path/TOOL`. The builder uses a fresh run directory, quarantines an old destination PDF, provisions nested output directories, retains real commands/logs/exit states, checks stability and source integrity, and publishes only a verified new PDF. Exit 0 is verified build/publication; exit 2 is source/build/unresolved findings; exit 1 is invocation/tool/I/O/timeout failure.

For multi-AUX or required `latexmk` workflows, use the actual task-compatible commands rather than forcing this builder. Keep build state under `/app/work`, retain each pass log, and diagnose the earliest causal error plus independent later errors. Never claim success by suppressing errors, skipping bibliography, reusing stale output, or deleting unresolved content.

## 4. Inspect real output

After a successful build, use the declared PDF tools when available:

```bash
python3 /skills/weekly-skill/scripts/pdf_inspect.py --pdf /app/output/project.pdf --output-dir /app/output/previews --report /app/work/pdf-inspection.json --pdftotext /actual/path/pdftotext --pdftoppm /actual/path/pdftoppm
```

The tool uses an isolated run directory and supports environments without `pdfinfo`. Its `ready_for_visual_review` status is not a quality claim. Inspect selected PNGs for clipping, overflow, malformed mathematics, missing glyphs, unresolved markers, empty fields, and template compliance; fix material defects and rebuild. A PDF never substitutes for editable source.

## 5. Deliver a complete honest result

Write `/app/output/result.json` with every original `output_contract` field unchanged in name and final type. Add or complete:

- `case_id`: exact input identifier;
- `status`: `success` only when requested content and required build/visual checks pass, `partial` for a usable artifact with named unresolved limits, `failed` when no usable artifact exists;
- `artifacts`: output-root-relative paths and roles for source, dependencies, PDF/previews, and evidence;
- `sources`: existing source path, precise locator, and specific supported claim/edit;
- `changes`: substantive before/after edits, reasons, and sources;
- `build`: observed engine, class/template, bibliography, commands, pass states, versions, report/log paths, and warnings;
- `uncertainty`: concrete gaps, conflicts, unverified items, and required human decisions.

Copy final reports and task-relevant logs to `/app/output/evidence` before listing them as artifacts. Verify every path exists and corresponds to the delivered source. `contract_audit.py` can check common contract representations and artifact/source semantics when its schema support matches the actual case; inspect any warning manually rather than forcing scientific values into placeholders.

If time is limited, preserve the best actual editable result and name its limits. Material missing, inability to judge, and execution failure remain distinct. Do not invent benchmark scores or software state.

See `references/usage.md` for full tool interfaces, dependencies, limitations, self-checks, and a synthetic example.
