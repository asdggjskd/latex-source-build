#!/usr/bin/env python3
"""Static LaTeX project audit; deliberately does not claim to compile TeX."""

import argparse
import hashlib
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

AUDIT_VERSION = "1.0"
GRAPHIC_EXTENSIONS = ("", ".pdf", ".png", ".jpg", ".jpeg", ".eps", ".ps", ".svg")
INCLUDE_RE = re.compile(r"\\(?:input|include|subfile)\s*(?:\[[^\]]*\])?\s*\{([^{}]+)\}")
LABEL_RE = re.compile(r"\\label\s*\{([^{}]+)\}")
REF_RE = re.compile(
    r"\\(?:eqref|autoref|pageref|nameref|vref|fref|cref|Cref|ref)\s*\{([^{}]+)\}"
)
CITE_RE = re.compile(
    r"\\(?:[A-Za-z]*cite[A-Za-z]*|nocite)\*?(?:\s*\[[^\]]*\]){0,2}\s*\{([^{}]+)\}",
    re.IGNORECASE,
)
BIB_RE = re.compile(r"\\bibliography\s*\{([^{}]+)\}")
ADDBIB_RE = re.compile(r"\\addbibresource\s*(?:\[[^\]]*\])?\s*\{([^{}]+)\}")
GRAPHICS_RE = re.compile(r"\\includegraphics\s*(?:\[[^\]]*\])?\s*\{([^{}]+)\}")
GRAPHICSPATH_RE = re.compile(r"\\graphicspath\s*\{((?:\s*\{[^{}]*\})+)\s*\}")
ENV_RE = re.compile(r"\\(begin|end)\s*\{([^{}]+)\}")
BIB_ENTRY_RE = re.compile(r"@([A-Za-z]+)\s*[\{(]\s*([^,\s]+)\s*,")
PLACEHOLDER_RE = re.compile(r"\b(?:TODO|TBD|FIXME|PLACEHOLDER)\b|待补|待定", re.IGNORECASE)


def strip_comments(text):
    """Remove unescaped comments while retaining line numbers."""
    output = []
    for line in text.splitlines(keepends=True):
        cut = None
        for index, char in enumerate(line):
            if char != "%":
                continue
            backslashes = 0
            cursor = index - 1
            while cursor >= 0 and line[cursor] == "\\":
                backslashes += 1
                cursor -= 1
            if backslashes % 2 == 0:
                cut = index
                break
        if cut is None:
            output.append(line)
        else:
            ending = "\n" if line.endswith("\n") else ""
            output.append(line[:cut] + ending)
    return "".join(output)


def line_number(text, offset):
    return text.count("\n", 0, offset) + 1


def split_keys(value):
    return [key.strip() for key in value.split(",") if key.strip()]


class Auditor:
    def __init__(self, root, main):
        self.root = root.resolve()
        self.main = self._main_path(main)
        self.texts = {}
        self.raw_texts = {}
        self.issues = []
        self.labels = defaultdict(list)
        self.refs = []
        self.citations = []
        self.bib_requests = []
        self.graphic_requests = []
        self.graphic_dirs = []
        self.bib_entries = defaultdict(list)
        self.bib_hashes = {}

    def _main_path(self, main):
        candidate = Path(main)
        if not candidate.is_absolute():
            candidate = self.root / candidate
        candidate = candidate.resolve()
        try:
            candidate.relative_to(self.root)
        except ValueError:
            raise ValueError("main file must be inside the project root")
        return candidate

    def relative(self, path):
        try:
            return path.resolve().relative_to(self.root).as_posix()
        except (ValueError, OSError):
            return str(path)

    def location(self, path, text, offset):
        return {"file": self.relative(path), "line": line_number(text, offset)}

    def add_issue(self, severity, code, message, location=None):
        issue = {"severity": severity, "code": code, "message": message}
        if location:
            issue.update(location)
        self.issues.append(issue)

    def resolve_tex(self, name, base):
        name = name.strip().strip('"')
        if not name or "\\" in name or "{" in name or "}" in name:
            return None
        candidate = Path(name)
        if candidate.is_absolute() or ".." in candidate.parts:
            return None
        choices = [name] if Path(name).suffix else [name + ".tex", name]
        for folder in (base.parent, self.root):
            for choice in choices:
                path = (folder / choice).resolve()
                try:
                    path.relative_to(self.root)
                except ValueError:
                    continue
                if path.is_file():
                    return path
        return None

    def read_tex(self, path):
        if path in self.texts:
            return
        try:
            raw = path.read_text(encoding="utf-8-sig")
        except UnicodeDecodeError as exc:
            self.add_issue("error", "encoding", f"Not UTF-8 LaTeX source: {exc}", {"file": self.relative(path)})
            self.texts[path] = ""
            self.raw_texts[path] = ""
            return
        except OSError as exc:
            self.add_issue("error", "read_failed", str(exc), {"file": self.relative(path)})
            self.texts[path] = ""
            self.raw_texts[path] = ""
            return

        self.raw_texts[path] = raw
        text = strip_comments(raw)
        self.texts[path] = text

        stack = []
        for match in ENV_RE.finditer(text):
            action, environment = match.group(1), match.group(2).strip()
            loc = self.location(path, text, match.start())
            if action == "begin":
                stack.append((environment, loc))
            elif not stack:
                self.add_issue("error", "environment_unopened", f"Unexpected end of {environment}", loc)
            elif stack[-1][0] != environment:
                opened, opened_loc = stack[-1]
                self.add_issue(
                    "error",
                    "environment_mismatch",
                    f"End of {environment} does not match {opened} opened at line {opened_loc['line']}",
                    loc,
                )
                stack.pop()
            else:
                stack.pop()
        for environment, loc in stack:
            self.add_issue("error", "environment_unclosed", f"Environment {environment} is not closed", loc)

        for match in LABEL_RE.finditer(text):
            key = match.group(1).strip()
            if key:
                self.labels[key].append(self.location(path, text, match.start()))
        for match in REF_RE.finditer(text):
            for key in split_keys(match.group(1)):
                self.refs.append((key, self.location(path, text, match.start())))
        for match in CITE_RE.finditer(text):
            for key in split_keys(match.group(1)):
                if key != "*":
                    self.citations.append((key, self.location(path, text, match.start())))
        for match in BIB_RE.finditer(text):
            for name in split_keys(match.group(1)):
                self.bib_requests.append((name, path, False, self.location(path, text, match.start())))
        for match in ADDBIB_RE.finditer(text):
            name = match.group(1).strip()
            if name:
                self.bib_requests.append((name, path, True, self.location(path, text, match.start())))
        for match in GRAPHICS_RE.finditer(text):
            name = match.group(1).strip()
            if name:
                self.graphic_requests.append((name, path, self.location(path, text, match.start())))
        for match in GRAPHICSPATH_RE.finditer(text):
            for directory in re.findall(r"\{([^{}]*)\}", match.group(1)):
                if directory.strip():
                    self.graphic_dirs.append((path.parent, directory.strip()))
        for match in INCLUDE_RE.finditer(text):
            name = match.group(1).strip()
            include = self.resolve_tex(name, path)
            if include is None:
                self.add_issue(
                    "error",
                    "missing_input",
                    f"Cannot resolve input {name!r} inside the project root",
                    self.location(path, text, match.start()),
                )
            else:
                self.read_tex(include)

    def resolve_related(self, name, base, extensions, require_suffix=False):
        name = name.strip().strip('"')
        if not name or "\\" in name or "{" in name or "}" in name:
            return None
        candidate = Path(name)
        if candidate.is_absolute() or ".." in candidate.parts:
            return None
        names = [name]
        if not require_suffix and not Path(name).suffix:
            names = [name + extension for extension in extensions]
        for folder in (base.parent, self.root):
            for choice in names:
                path = (folder / choice).resolve()
                try:
                    path.relative_to(self.root)
                except ValueError:
                    continue
                if path.is_file():
                    return path
        return None

    def read_bibliographies(self):
        seen = set()
        for name, base, require_suffix, loc in self.bib_requests:
            path = self.resolve_related(name, base, (".bib",), require_suffix)
            if path is None:
                self.add_issue("error", "missing_bibliography", f"Cannot resolve bibliography {name!r}", loc)
                continue
            if path in seen:
                continue
            seen.add(path)
            try:
                raw_bytes = path.read_bytes()
                raw = raw_bytes.decode("utf-8-sig")
                self.bib_hashes[self.relative(path)] = hashlib.sha256(raw_bytes).hexdigest()
            except (OSError, UnicodeDecodeError) as exc:
                self.add_issue("error", "bibliography_read_failed", str(exc), {"file": self.relative(path)})
                continue
            text = strip_comments(raw)
            for match in BIB_ENTRY_RE.finditer(text):
                entry_type, key = match.group(1).lower(), match.group(2).strip()
                if entry_type not in ("string", "preamble", "comment") and key:
                    self.bib_entries[key].append(self.location(path, text, match.start()))

    def check_graphics(self):
        directories = [(base, directory) for base, directory in self.graphic_dirs]
        for name, base, loc in self.graphic_requests:
            candidates = [(base, ""), (self.root, "")] + directories
            found = False
            dynamic = "\\" in name or "{" in name or "}" in name
            if dynamic:
                self.add_issue("warning", "dynamic_graphic", f"Dynamic graphic path requires manual inspection: {name}", loc)
                continue
            for folder, prefix in candidates:
                target_name = prefix.rstrip("/\\") + "/" + name if prefix else name
                if self.resolve_related(target_name, folder, GRAPHIC_EXTENSIONS):
                    found = True
                    break
            if not found:
                self.add_issue("error", "missing_graphic", f"Cannot resolve graphic {name!r}", loc)

    def finish(self):
        self.read_bibliographies()
        self.check_graphics()
        for key, locations in sorted(self.labels.items()):
            if len(locations) > 1:
                self.add_issue("error", "duplicate_label", f"Label {key!r} is defined {len(locations)} times", locations[1])
        for key, loc in self.refs:
            if key not in self.labels:
                self.add_issue("error", "undefined_reference", f"No static label found for {key!r}", loc)
        for key, locations in sorted(self.bib_entries.items()):
            if len(locations) > 1:
                self.add_issue("error", "duplicate_bibkey", f"Bibliography key {key!r} is duplicated", locations[1])
        for key, loc in self.citations:
            if key not in self.bib_entries:
                self.add_issue("error", "undefined_citation", f"No static bibliography entry found for {key!r}", loc)
        for path, raw in self.raw_texts.items():
            for match in PLACEHOLDER_RE.finditer(raw):
                self.add_issue(
                    "warning",
                    "placeholder",
                    f"Placeholder marker {match.group(0)!r} requires confirmation",
                    self.location(path, raw, match.start()),
                )

    def run(self):
        if not self.main.is_file():
            self.add_issue("error", "missing_main", f"Main file does not exist: {self.relative(self.main)}")
        else:
            self.read_tex(self.main)
            self.finish()
        errors = sum(issue["severity"] == "error" for issue in self.issues)
        warnings = sum(issue["severity"] == "warning" for issue in self.issues)
        order = {"error": 0, "warning": 1}
        self.issues.sort(key=lambda item: (order.get(item["severity"], 9), item.get("file", ""), item.get("line", 0), item["code"]))
        return {
            "audit_version": AUDIT_VERSION,
            "audit_kind": "static_latex_project_audit",
            "status": "issues" if errors else "pass",
            "main": self.relative(self.main),
            "summary": {
                "errors": errors,
                "warnings": warnings,
                "tex_files": len(self.texts),
                "labels": len(self.labels),
                "references": len(self.refs),
                "citations": len(self.citations),
                "bib_entries": len(self.bib_entries),
                "graphics": len(self.graphic_requests),
            },
            "issues": self.issues,
            "bibliography_sha256": dict(sorted(self.bib_hashes.items())),
            "limitations": [
                "A pass is not a successful TeX compilation or a visual/layout check.",
                "Generated labels, citations, paths, and nonstandard macros require manual verification.",
            ],
        }


def parse_args(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True, help="LaTeX project root")
    parser.add_argument("--main", required=True, help="Main .tex path, relative to root or absolute")
    parser.add_argument("--output", required=True, help="JSON report path")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    output = Path(args.output)
    try:
        root = Path(args.root)
        if not root.is_dir():
            raise ValueError(f"Project root is not a directory: {root}")
        report = Auditor(root, args.main).run()
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    except (OSError, ValueError) as exc:
        print(f"latex_audit: {exc}", file=sys.stderr)
        return 1
    summary = report["summary"]
    print(
        f"latex_audit status={report['status']} errors={summary['errors']} "
        f"warnings={summary['warnings']} output={output}"
    )
    return 2 if summary["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())
