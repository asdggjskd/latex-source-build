#!/usr/bin/env python3
"""Stage an actual case without inventing content or modifying its inputs."""

import argparse
import hashlib
import json
import re
import shutil
import sys
from pathlib import Path

BOOTSTRAP_VERSION = "1.0"
TEX_PATH_RE = re.compile(r"(?i)(?:[A-Za-z0-9_.\-]+[\\/])*[A-Za-z0-9_.\-]+\.tex")


def sha256_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def is_within(path, root):
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False


def select_main(project, task_text):
    candidates = []
    referenced = {item.replace("\\", "/").lower() for item in TEX_PATH_RE.findall(task_text)}
    for path in sorted(project.rglob("*.tex")):
        relative = path.relative_to(project).as_posix()
        text = path.read_text(encoding="utf-8-sig", errors="replace")
        has_class = bool(re.search(r"(?m)^\s*\\documentclass(?:\[[^\]]*\])?\s*\{", text))
        has_document = "\\begin{document}" in text
        if not has_class and not has_document:
            continue
        score = (10 if has_class else 0) + (10 if has_document else 0)
        lower = relative.lower()
        if lower in referenced or any(ref.endswith("/" + lower) for ref in referenced):
            score += 30
        if path.name.lower() in referenced:
            score += 20
        if path.stem.lower() in ("main", "paper", "thesis", "report"):
            score += 3
        candidates.append({"path": relative, "score": score, "documentclass": has_class, "begin_document": has_document})
    candidates.sort(key=lambda item: (-item["score"], item["path"]))
    return candidates


def bootstrap(args):
    input_root = Path(args.input_root).resolve()
    case_path = Path(args.case).resolve()
    task_path = Path(args.task).resolve()
    output_root = Path(args.output_root).resolve()
    project = output_root / "project"
    plan_path = Path(args.plan).resolve()
    if not input_root.is_dir():
        raise ValueError(f"Input root does not exist: {input_root}")
    if not case_path.is_file() or not task_path.is_file():
        raise ValueError("Both actual case.json and task.md must exist")
    if not is_within(case_path, input_root) or not is_within(task_path, input_root):
        raise ValueError("case.json and task.md must be inside the input root")
    if is_within(output_root, input_root) or is_within(plan_path, input_root):
        raise ValueError("Output root and plan must not be inside the input root")
    case = json.loads(case_path.read_text(encoding="utf-8-sig"))
    if not isinstance(case, dict) or not isinstance(case.get("case_id"), (str, int)):
        raise ValueError("case.json must contain a scalar case_id")
    if "output_contract" not in case:
        raise ValueError("case.json has no output_contract")
    task_text = task_path.read_text(encoding="utf-8-sig")
    if not task_text.strip():
        raise ValueError("task.md is empty")
    source_files = sorted(path for path in input_root.rglob("*") if path.is_file())
    symlinks = [str(path) for path in input_root.rglob("*") if path.is_symlink()]
    if symlinks:
        raise ValueError("Input symlinks require manual dependency resolution: " + ", ".join(symlinks[:5]))
    if project.is_symlink():
        raise ValueError("Staged project path must not be a symlink")
    resolved_project = project.resolve()
    if not is_within(resolved_project, output_root) or is_within(resolved_project, input_root):
        raise ValueError("Resolved project must remain inside output root and outside input root")
    if project.exists() and any(project.iterdir()):
        raise ValueError(f"Refusing to overwrite nonempty project: {project}")
    project.mkdir(parents=True, exist_ok=True)
    inventory = []
    for source in source_files:
        relative = source.relative_to(input_root)
        destination = project / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, destination)
        inventory.append({"path": relative.as_posix(), "bytes": destination.stat().st_size, "sha256": sha256_file(destination)})
    candidates = select_main(project, task_text)
    warnings = []
    if len(candidates) > 1:
        warnings.append("Multiple entry candidates exist; confirm the selected main against task and template evidence")
    if not candidates and list(project.rglob("*.tex")):
        warnings.append("TeX fragments exist but no complete entry point was detected; inspect them before generating a new main")
    selected = candidates[0]["path"] if candidates else None
    plan = {
        "bootstrap_version": BOOTSTRAP_VERSION,
        "case_id": case["case_id"],
        "output_contract": case["output_contract"],
        "task_path": str(task_path),
        "original_input_root": str(input_root),
        "project_root": str(project),
        "main": selected,
        "entry_candidates": candidates,
        "operation_hint": "existing_project" if selected else "generation_or_fragment_assembly_required",
        "files": inventory,
        "warnings": warnings,
        "limitations": [
            "Entry-point ranking is structural; the Agent must verify it against the task and template.",
            "Copying and hashing materials do not establish scientific completeness, compilation, or visual quality.",
            "No result.json or scientific content is generated automatically; the Agent must derive them from actual materials.",
        ],
    }
    plan_path.parent.mkdir(parents=True, exist_ok=True)
    plan_path.write_text(json.dumps(plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    return plan


def parse_args(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-root", required=True)
    parser.add_argument("--case", required=True)
    parser.add_argument("--task", required=True)
    parser.add_argument("--output-root", required=True)
    parser.add_argument("--plan", required=True)
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    try:
        plan = bootstrap(args)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
        print(f"case_bootstrap: {exc}", file=sys.stderr)
        return 1
    print(json.dumps({
        "status": "staged",
        "case_id": plan["case_id"],
        "project": plan["project_root"],
        "main": plan["main"],
        "files": len(plan["files"]),
        "operation_hint": plan["operation_hint"],
        "plan": str(Path(args.plan).resolve()),
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
