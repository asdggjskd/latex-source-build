#!/usr/bin/env python3
"""Run an explicit LaTeX/BibTeX/Biber build and retain reproducible evidence."""

import argparse
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

BUILD_VERSION = "1.1"
FILE_LINE_ERROR_RE = re.compile(r"^(?P<file>.*?):(?P<line>\d+):\s*(?P<message>.+)$")
TEX_ERROR_RE = re.compile(r"^!\s*(?P<message>.+)$")
RERUN_RE = re.compile(
    r"please\s+rerun\b|\brerun\s+(?:to|get|latex|the)\b|\brerun\.\s*$|label\(s\)\s+may\s+have\s+changed",
    re.IGNORECASE,
)
UNDEFINED_REFERENCE_RE = re.compile(r"reference .*undefined|there were undefined references", re.IGNORECASE)
UNDEFINED_CITATION_RE = re.compile(r"citation .*undefined|there were undefined citations", re.IGNORECASE)
WARNING_RE = re.compile(
    r"(?:overfull|underfull|missing character|(?:latex|package|class|font) warning|^warning--|\bwarn\b)",
    re.IGNORECASE,
)


def sha256_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def relative(path, root):
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except (ValueError, OSError):
        return str(path)


def source_snapshot(root):
    files = {}
    symlinks = {}
    for path in sorted(root.rglob("*")):
        name = relative(path, root)
        if path.is_symlink():
            symlinks[name] = os.readlink(path)
            if path.is_file():
                files[name] = sha256_file(path)
        elif path.is_file():
            files[name] = sha256_file(path)
    return {"files": files, "symlinks": symlinks}


def snapshot_changes(before, after):
    changes = []
    for category in ("files", "symlinks"):
        old = before[category]
        new = after[category]
        for name in sorted(old.keys() - new.keys()):
            changes.append({"path": name, "kind": category, "change": "removed"})
        for name in sorted(new.keys() - old.keys()):
            changes.append({"path": name, "kind": category, "change": "added"})
        for name in sorted(old.keys() & new.keys()):
            if old[name] != new[name]:
                changes.append({"path": name, "kind": category, "change": "modified"})
    return changes


def resolve_inside(root, value, label):
    path = Path(value)
    if not path.is_absolute():
        path = root / path
    path = path.resolve()
    try:
        path.relative_to(root)
    except ValueError:
        raise ValueError(f"{label} must be inside the project root")
    return path


def resolve_executable(value):
    if not value:
        return None
    candidate = Path(value)
    if candidate.is_absolute() or candidate.parent != Path("."):
        if candidate.is_file():
            return str(candidate.resolve())
        return None
    return shutil.which(value)


def provision_output_directories(root, run_dir):
    """Mirror source subdirectories so nested \\include aux files can be written."""
    for path in sorted(root.rglob("*")):
        if path.is_symlink() or not path.is_dir():
            continue
        target = run_dir / path.relative_to(root)
        target.mkdir(parents=True, exist_ok=True)


def analyze_logs(paths):
    errors = []
    warnings = []
    rerun_required = False
    undefined_references = False
    undefined_citations = False
    seen = set()
    for path in paths:
        if not path or not path.is_file():
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        for line_number, line in enumerate(text.splitlines(), 1):
            stripped = line.strip()
            if not stripped:
                continue
            if RERUN_RE.search(stripped):
                rerun_required = True
            if UNDEFINED_REFERENCE_RE.search(stripped):
                undefined_references = True
            if UNDEFINED_CITATION_RE.search(stripped):
                undefined_citations = True
            match = FILE_LINE_ERROR_RE.match(stripped)
            if match and not stripped.startswith("!"):
                item = {
                    "code": "tex_error",
                    "file": match.group("file"),
                    "line": int(match.group("line")),
                    "message": match.group("message"),
                    "log": str(path),
                    "log_line": line_number,
                }
                key = ("error", item["file"], item["line"], item["message"])
                if key not in seen:
                    seen.add(key)
                    errors.append(item)
                continue
            match = TEX_ERROR_RE.match(stripped)
            if match:
                message = match.group("message")
                item = {"code": "tex_error", "message": message, "log": str(path), "log_line": line_number}
                key = ("error", message)
                if key not in seen:
                    seen.add(key)
                    errors.append(item)
                continue
            if WARNING_RE.search(stripped):
                item = {"code": "tex_warning", "message": stripped, "log": str(path), "log_line": line_number}
                key = ("warning", stripped)
                if key not in seen:
                    seen.add(key)
                    warnings.append(item)
    return {
        "errors": errors,
        "warnings": warnings,
        "rerun_required": rerun_required,
        "undefined_references": undefined_references,
        "undefined_citations": undefined_citations,
    }


def execute_command(command, cwd, log_path, timeout, env=None):
    started = time.monotonic()
    record = {
        "command": [str(part) for part in command],
        "working_directory": str(cwd),
        "log": str(log_path),
        "exit_code": None,
        "duration_seconds": None,
        "runtime_error": None,
    }
    process = None
    try:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        with log_path.open("wb") as stream:
            options = {}
            if os.name == "posix":
                options["start_new_session"] = True
            process = subprocess.Popen(
                [str(part) for part in command],
                cwd=str(cwd),
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=stream,
                stderr=subprocess.STDOUT,
                **options,
            )
            try:
                record["exit_code"] = process.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                record["runtime_error"] = f"command exceeded {timeout} seconds"
                if os.name == "posix":
                    os.killpg(process.pid, signal.SIGKILL)
                else:
                    process.kill()
                process.wait()
                stream.write(("\nlatex_build: " + record["runtime_error"] + "\n").encode("utf-8"))
    except OSError as exc:
        record["runtime_error"] = str(exc)
    finally:
        if process is not None and process.poll() is None:
            process.kill()
            process.wait()
    record["duration_seconds"] = round(time.monotonic() - started, 3)
    return record


def first_log_line(path):
    if not path.is_file():
        return None
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if line.strip():
            return line.strip()
    return None


def build_environment(root, main):
    env = os.environ.copy()
    search = os.pathsep.join([str(main.parent), str(root), ""])
    for variable in ("TEXINPUTS", "BIBINPUTS", "BSTINPUTS"):
        previous = env.get(variable)
        env[variable] = search if not previous else search + os.pathsep + previous
    return env


def parse_args(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True, help="Delivered LaTeX project root")
    parser.add_argument("--main", required=True, help="Main .tex path relative to root")
    parser.add_argument("--build-dir", required=True, help="Auxiliary/log directory outside the project root")
    parser.add_argument("--report", required=True, help="JSON build report path")
    parser.add_argument("--pdf", required=True, help="Destination for the final PDF on success")
    parser.add_argument("--engine", required=True, help="Actual TeX engine executable or absolute path")
    parser.add_argument("--engine-arg", action="append", default=[], help="Additional engine argument; repeatable")
    parser.add_argument("--bibliography", choices=("bibtex", "biber", "none"), required=True)
    parser.add_argument("--bib-tool", help="Actual BibTeX/Biber executable or absolute path")
    parser.add_argument("--max-passes", type=int, default=5, help="Maximum TeX passes, 2 through 8")
    parser.add_argument("--timeout", type=int, default=120, help="Per-command timeout in seconds")
    return parser.parse_args(argv)


def run_build(args):
    root = Path(args.root).resolve()
    build_dir = Path(args.build_dir).resolve()
    report_path = Path(args.report).resolve()
    pdf_destination = Path(args.pdf).resolve()
    report = {
        "build_version": BUILD_VERSION,
        "build_kind": "explicit_tex_bibliography_sequence",
        "status": "failed",
        "root": str(root),
        "main": args.main,
        "run_directory": None,
        "engine_requested": args.engine,
        "engine_resolved": None,
        "bibliography_requested": args.bibliography,
        "bibliography_resolved": None,
        "bibliography_tool": None,
        "tool_versions": {},
        "commands": [],
        "analysis": None,
        "bibliography_analysis": None,
        "source_sha256_before": None,
        "source_sha256_after": None,
        "source_symlinks_before": None,
        "source_symlinks_after": None,
        "source_tree_unchanged": None,
        "source_changes": None,
        "pdf": None,
        "pdf_sha256": None,
        "previous_pdf_quarantine": None,
        "error": None,
        "limitations": [
            "This report records actual subprocess execution; it does not infer a successful build from source inspection.",
            "Log analysis is diagnostic and does not replace visual PDF inspection or task-specific scientific checks.",
            "Only one main job with at most one BibTeX/Biber invocation is automated; multi-AUX workflows require a manual sequence.",
            "POSIX timeouts terminate the process group; other platforms guarantee only direct-child termination.",
        ],
    }
    exit_code = 1
    before = None
    try:
        if not root.is_dir():
            raise ValueError(f"Project root is not a directory: {root}")
        main = resolve_inside(root, args.main, "main file")
        if not main.is_file():
            raise ValueError(f"Main file does not exist: {main}")
        if build_dir == root or root in build_dir.parents:
            raise ValueError("build directory must be outside the project root")
        if root in report_path.parents:
            raise ValueError("build report must be outside the project root")
        if root in pdf_destination.parents:
            raise ValueError("PDF destination must be outside the source project root")
        if pdf_destination == report_path:
            raise ValueError("PDF destination and JSON report must be different files")
        if pdf_destination.exists() and not pdf_destination.is_file():
            raise ValueError("PDF destination is not a file path")
        if report_path.exists() and not report_path.is_file():
            raise ValueError("report destination is not a file path")
        if not 2 <= args.max_passes <= 8:
            raise ValueError("max passes must be between 2 and 8")
        if args.timeout <= 0:
            raise ValueError("timeout must be positive")
        bibliography = args.bibliography
        minimum_passes = 3 if bibliography != "none" else 2
        if args.max_passes < minimum_passes:
            raise ValueError(f"{bibliography} builds require at least {minimum_passes} TeX passes")
        build_dir.mkdir(parents=True, exist_ok=True)
        report_path.parent.mkdir(parents=True, exist_ok=True)
        run_dir = Path(tempfile.mkdtemp(prefix="run-", dir=build_dir))
        report["run_directory"] = str(run_dir)
        provision_output_directories(main.parent, run_dir)
        before = source_snapshot(root)
        report["source_sha256_before"] = before["files"]
        report["source_symlinks_before"] = before["symlinks"]
        report["bibliography_resolved"] = bibliography
        if pdf_destination.is_file():
            quarantine = run_dir / f"previous-output-{os.getpid()}-{time.time_ns()}.pdf"
            previous_hash = sha256_file(pdf_destination)
            shutil.move(str(pdf_destination), str(quarantine))
            report["previous_pdf_quarantine"] = {"path": str(quarantine), "sha256": previous_hash}

        engine = resolve_executable(args.engine)
        report["engine_resolved"] = engine
        if engine is None:
            raise ValueError(f"TeX engine is unavailable: {args.engine}")
        bib_tool = None
        if bibliography != "none":
            bib_tool = resolve_executable(args.bib_tool or bibliography)
            if bib_tool is None:
                raise ValueError(f"Bibliography tool is unavailable: {args.bib_tool or bibliography}")
        report["bibliography_tool"] = bib_tool

        version_record = execute_command([engine, "--version"], root, run_dir / "version-engine.log", min(args.timeout, 20))
        report["commands"].append(version_record)
        if version_record["exit_code"] == 0 and not version_record["runtime_error"]:
            report["tool_versions"]["engine"] = first_log_line(run_dir / "version-engine.log")
        else:
            report["tool_versions"]["engine"] = None
        if bib_tool:
            version_record = execute_command([bib_tool, "--version"], run_dir, run_dir / "version-bibliography.log", min(args.timeout, 20))
            report["commands"].append(version_record)
            if version_record["exit_code"] == 0 and not version_record["runtime_error"]:
                report["tool_versions"]["bibliography"] = first_log_line(run_dir / "version-bibliography.log")
            else:
                report["tool_versions"]["bibliography"] = None

        env = build_environment(root, main)
        job = main.stem
        built_pdf = run_dir / (job + ".pdf")
        tex_log = run_dir / (job + ".log")
        engine_base = [
            engine,
            "-file-line-error",
            "-interaction=nonstopmode",
            "-halt-on-error",
            *args.engine_arg,
            f"-output-directory={run_dir}",
            main.name,
        ]
        final_analysis = None
        for pass_number in range(1, args.max_passes + 1):
            console_log = run_dir / f"console-tex-pass-{pass_number:02d}.log"
            record = execute_command(engine_base, main.parent, console_log, args.timeout, env)
            record["role"] = "tex"
            record["pass"] = pass_number
            report["commands"].append(record)
            final_analysis = analyze_logs([console_log, tex_log])
            report["analysis"] = final_analysis
            if record["runtime_error"]:
                report["error"] = record["runtime_error"]
                exit_code = 1
                break
            if record["exit_code"] != 0:
                report["error"] = f"TeX pass {pass_number} exited with {record['exit_code']}"
                exit_code = 2
                break
            if final_analysis["errors"]:
                report["error"] = "TeX log contains an error-level diagnostic"
                exit_code = 2
                break
            if pass_number == 1 and bibliography != "none":
                bib_log = run_dir / f"console-{bibliography}.log"
                bib_record = execute_command([bib_tool, job], run_dir, bib_log, args.timeout, env)
                bib_record["role"] = "bibliography"
                report["commands"].append(bib_record)
                bib_analysis = analyze_logs([bib_log])
                report["bibliography_analysis"] = bib_analysis
                if bib_record["runtime_error"]:
                    report["error"] = bib_record["runtime_error"]
                    exit_code = 1
                    break
                if bib_record["exit_code"] != 0 or bib_analysis["errors"]:
                    report["error"] = f"{bibliography} failed; inspect its retained log"
                    exit_code = 2
                    break
            if pass_number >= minimum_passes and built_pdf.is_file():
                unresolved = final_analysis["undefined_references"] or final_analysis["undefined_citations"]
                if not final_analysis["rerun_required"] and not unresolved:
                    report["error"] = None
                    exit_code = 0
                    break
        else:
            if not built_pdf.is_file():
                report["error"] = "TeX commands completed without producing a new PDF"
            else:
                report["error"] = "Build did not stabilize within the requested TeX passes"
            exit_code = 2
        if exit_code != 0 and report["error"] is None:
            if not built_pdf.is_file():
                report["error"] = "TeX commands completed without producing the expected PDF"
            else:
                report["error"] = "Unresolved references, citations, or rerun requests remain"
            if exit_code == 1 and not any(record["runtime_error"] for record in report["commands"]):
                exit_code = 2
    except (OSError, ValueError) as exc:
        report["status"] = "failed"
        report["error"] = str(exc)
        exit_code = 1
    finally:
        if before is not None and root.is_dir():
            try:
                after = source_snapshot(root)
                report["source_sha256_after"] = after["files"]
                report["source_symlinks_after"] = after["symlinks"]
                changes = snapshot_changes(before, after)
                report["source_changes"] = changes
                report["source_tree_unchanged"] = not changes
                if changes:
                    report["error"] = (report["error"] + "; " if report["error"] else "") + "build commands modified the source tree"
                    report["status"] = "failed"
                    exit_code = 2
            except OSError as exc:
                report["source_tree_unchanged"] = None
                report["error"] = (report["error"] + "; " if report["error"] else "") + f"source verification failed: {exc}"
                if exit_code == 0:
                    exit_code = 1
                    report["status"] = "failed"
        if exit_code == 0:
            staging = None
            try:
                if not built_pdf.is_file():
                    raise ValueError("newly produced PDF disappeared before publication")
                pdf_destination.parent.mkdir(parents=True, exist_ok=True)
                staging = pdf_destination.with_name(f".{pdf_destination.name}.{os.getpid()}-{time.time_ns()}.tmp")
                shutil.copy2(built_pdf, staging)
                pdf_hash = sha256_file(staging)
                os.replace(staging, pdf_destination)
                if sha256_file(pdf_destination) != pdf_hash:
                    raise OSError("published PDF hash does not match the staged build")
                report["pdf"] = str(pdf_destination)
                report["pdf_sha256"] = pdf_hash
                report["status"] = "success"
            except (OSError, ValueError) as exc:
                report["status"] = "failed"
                report["error"] = (report["error"] + "; " if report["error"] else "") + f"PDF publication failed: {exc}"
                exit_code = 1
            finally:
                if staging is not None and staging.is_file():
                    staging.unlink()
        try:
            report_path.parent.mkdir(parents=True, exist_ok=True)
            report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
        except OSError as exc:
            print(f"latex_build: cannot write report: {exc}", file=sys.stderr)
            return 1
    return exit_code


def main(argv=None):
    args = parse_args(argv)
    code = run_build(args)
    print(f"latex_build status={'success' if code == 0 else 'failed'} exit={code} report={Path(args.report).resolve()}")
    return code


if __name__ == "__main__":
    sys.exit(main())
