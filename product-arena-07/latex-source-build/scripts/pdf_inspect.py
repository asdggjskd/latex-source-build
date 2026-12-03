#!/usr/bin/env python3
"""Extract, render, and smoke-check an actual PDF without claiming visual review."""

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

INSPECT_VERSION = "1.0"
PAGES_RE = re.compile(r"^Pages:\s+(\d+)\s*$", re.MULTILINE)
SUSPICIOUS_RE = re.compile(r"\?\?|\[\?\]|undefined references?|undefined citations?|\bTODO\b|\bTBD\b|待补|待定", re.IGNORECASE)
DIAGNOSTIC_RE = re.compile(r"\b(?:warning|warn|syntax error|error|missing|could not|font)\b", re.IGNORECASE)


def sha256_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def resolve_executable(value):
    candidate = Path(value)
    if candidate.is_absolute() or candidate.parent != Path("."):
        return str(candidate.resolve()) if candidate.is_file() else None
    return shutil.which(value)


def run_command(command, cwd, log, timeout):
    record = {"command": [str(item) for item in command], "working_directory": str(cwd), "log": str(log), "exit_code": None, "runtime_error": None}
    try:
        log.parent.mkdir(parents=True, exist_ok=True)
        with log.open("wb") as stream:
            completed = subprocess.run(
                record["command"], cwd=str(cwd), stdin=subprocess.DEVNULL,
                stdout=stream, stderr=subprocess.STDOUT, timeout=timeout, check=False,
            )
        record["exit_code"] = completed.returncode
    except subprocess.TimeoutExpired:
        record["runtime_error"] = f"command exceeded {timeout} seconds"
    except OSError as exc:
        record["runtime_error"] = str(exc)
    return record


def log_diagnostics(path):
    if not path.is_file():
        return []
    return [
        f"{path.name}:{line_number}: {line.strip()}"
        for line_number, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1)
        if DIAGNOSTIC_RE.search(line)
    ]


def inspect_pdf(args):
    pdf = Path(args.pdf).resolve()
    output_dir = Path(args.output_dir).resolve()
    report_path = Path(args.report).resolve()
    report = {
        "inspection_version": INSPECT_VERSION,
        "inspection_kind": "pdf_extract_render_smoke_check",
        "status": "failed",
        "pdf": str(pdf),
        "pdf_sha256": None,
        "page_count": None,
        "selected_pages": [],
        "render_mode": None,
        "run_directory": None,
        "commands": [],
        "rendered_pages": [],
        "text_path": None,
        "warnings": [],
        "error": None,
        "visual_inspection": "required",
        "limitations": [
            "Successful rendering and text extraction do not prove scientific correctness or visual quality.",
            "An Agent must inspect the selected rendered pages for clipping, overflow, malformed mathematics, and template compliance.",
        ],
    }
    code = 1
    try:
        if not pdf.is_file() or pdf.stat().st_size == 0:
            raise ValueError(f"PDF is missing or empty: {pdf}")
        output_dir.mkdir(parents=True, exist_ok=True)
        report_path.parent.mkdir(parents=True, exist_ok=True)
        requested_run = getattr(args, "run_dir", None)
        if requested_run:
            run_dir = Path(requested_run).resolve()
            try:
                run_dir.relative_to(output_dir)
            except ValueError as exc:
                raise ValueError("Explicit run directory must be inside output directory") from exc
            if run_dir == output_dir:
                raise ValueError("Run directory must be a child of output directory")
            run_dir.mkdir(parents=True, exist_ok=True)
            if any(run_dir.iterdir()):
                raise ValueError("Run directory is not empty; use a fresh directory")
        else:
            run_dir = Path(tempfile.mkdtemp(prefix="run-", dir=str(output_dir))).resolve()
        report["run_directory"] = str(run_dir)
        tools = {name: resolve_executable(value) for name, value in (
            ("pdftotext", args.pdftotext), ("pdftoppm", args.pdftoppm)
        )}
        missing = [name for name, value in tools.items() if value is None]
        if missing:
            raise ValueError("Unavailable PDF tools: " + ", ".join(missing))
        info_tool = resolve_executable(args.pdfinfo) if args.pdfinfo else None
        report["pdf_sha256"] = sha256_file(pdf)

        pages = None
        if info_tool:
            info_log = run_dir / "pdfinfo.log"
            info = run_command([info_tool, str(pdf)], run_dir, info_log, args.timeout)
            report["commands"].append(info)
            report["warnings"].extend(log_diagnostics(info_log))
            if info["runtime_error"] or info["exit_code"] != 0:
                report["warnings"].append("pdfinfo failed; falling back to all-page pdftoppm rendering")
            else:
                info_text = info_log.read_text(encoding="utf-8", errors="replace")
                match = PAGES_RE.search(info_text)
                if match:
                    pages = int(match.group(1))
                    if pages < 1:
                        raise ValueError("PDF has no pages")
                else:
                    report["warnings"].append("pdfinfo gave no page count; falling back to all-page rendering")
        else:
            report["warnings"].append("pdfinfo unavailable; using declared pdftoppm for all-page rendering")

        text_path = run_dir / "extracted.txt"
        text_log = run_dir / "pdftotext.log"
        text_record = run_command([tools["pdftotext"], "-layout", str(pdf), str(text_path)], run_dir, text_log, args.timeout)
        report["commands"].append(text_record)
        if text_record["runtime_error"] or text_record["exit_code"] != 0:
            raise RuntimeError("pdftotext failed; inspect pdftotext.log")
        report["text_path"] = str(text_path)
        report["warnings"].extend(log_diagnostics(text_log))
        extracted = text_path.read_text(encoding="utf-8", errors="replace") if text_path.is_file() else ""
        if not extracted.strip():
            report["warnings"].append("No extractable text; inspect whether the PDF is intentionally image-only")
        for match in SUSPICIOUS_RE.finditer(extracted):
            line = extracted.count("\n", 0, match.start()) + 1
            report["warnings"].append(f"Suspicious marker {match.group(0)!r} at extracted text line {line}")

        def image_record(page, image):
            if not image.is_file() or image.stat().st_size == 0:
                raise ValueError(f"Renderer produced no nonempty image for page {page}")
            return {"page": page, "path": str(image), "sha256": sha256_file(image), "bytes": image.stat().st_size}

        if pages is not None:
            report["render_mode"] = "representative_pages"
            selected = sorted(set([1, (pages + 1) // 2, pages]))
            report["page_count"] = pages
            report["selected_pages"] = selected
            for page in selected:
                prefix = run_dir / f"page-{page:03d}"
                log = run_dir / f"render-{page:03d}.log"
                command = [tools["pdftoppm"], "-f", str(page), "-l", str(page), "-singlefile", "-r", str(args.dpi), "-png", str(pdf), str(prefix)]
                render = run_command(command, run_dir, log, args.timeout)
                report["commands"].append(render)
                if render["runtime_error"] or render["exit_code"] != 0:
                    raise RuntimeError(f"pdftoppm failed for page {page}")
                report["warnings"].extend(log_diagnostics(log))
                report["rendered_pages"].append(image_record(page, prefix.with_suffix(".png")))
        else:
            report["render_mode"] = "all_pages_fallback"
            prefix = run_dir / "page"
            log = run_dir / "render-all.log"
            command = [tools["pdftoppm"], "-r", str(args.dpi), "-png", str(pdf), str(prefix)]
            render = run_command(command, run_dir, log, args.timeout)
            report["commands"].append(render)
            if render["runtime_error"] or render["exit_code"] != 0:
                raise RuntimeError("pdftoppm all-page rendering failed")
            report["warnings"].extend(log_diagnostics(log))
            images = []
            for image in run_dir.glob("page-*.png"):
                match = re.fullmatch(r"page-(\d+)\.png", image.name)
                if match:
                    images.append((int(match.group(1)), image))
            images.sort(key=lambda item: item[0])
            if not images:
                raise ValueError("Renderer produced no numbered pages")
            page_numbers = [page for page, _ in images]
            pages = max(page_numbers)
            if page_numbers != list(range(1, pages + 1)):
                raise ValueError("Rendered page numbers are not contiguous from 1")
            report["page_count"] = pages
            report["selected_pages"] = sorted(set([1, (pages + 1) // 2, pages]))
            report["rendered_pages"] = [image_record(page, image) for page, image in images]
        report["status"] = "ready_for_visual_review"
        code = 0
    except (OSError, ValueError, RuntimeError) as exc:
        report["error"] = str(exc)
        report["status"] = "failed"
        code = 1
    finally:
        try:
            report_path.parent.mkdir(parents=True, exist_ok=True)
            report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
        except OSError as exc:
            print(f"pdf_inspect: cannot write report: {exc}", file=sys.stderr)
            return 1
    return code


def parse_args(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pdf", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--run-dir", default=None, help="Optional precreated empty child directory; default is a fresh random child")
    parser.add_argument("--report", required=True)
    parser.add_argument("--pdfinfo", default=None, help="Optional page-count tool; pdftoppm all-page fallback is used when absent")
    parser.add_argument("--pdftotext", required=True)
    parser.add_argument("--pdftoppm", required=True)
    parser.add_argument("--dpi", type=int, default=120)
    parser.add_argument("--timeout", type=int, default=60)
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    if args.dpi < 72 or args.dpi > 300 or args.timeout <= 0:
        print("pdf_inspect: dpi must be 72-300 and timeout positive", file=sys.stderr)
        return 1
    code = inspect_pdf(args)
    print(f"pdf_inspect exit={code} report={Path(args.report).resolve()}")
    return code


if __name__ == "__main__":
    sys.exit(main())
