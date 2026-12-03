#!/usr/bin/env python3
"""Validate result.json against the original case contract and delivered artifacts."""

import argparse
import json
import sys
from pathlib import Path

AUDIT_VERSION = "1.0"


def add_issue(issues, severity, code, message, field=None):
    issue = {"severity": severity, "code": code, "message": message}
    if field is not None:
        issue["field"] = field
    issues.append(issue)


def parse_field_spec(name, spec):
    required = True
    types = []
    if isinstance(spec, str):
        types = [spec]
    elif isinstance(spec, dict):
        required = spec.get("required", not bool(spec.get("optional", False))) is not False
        raw_type = spec.get("type", spec.get("kind"))
        if isinstance(raw_type, str):
            types = [raw_type]
        elif isinstance(raw_type, list):
            types = [item for item in raw_type if isinstance(item, str)]
    elif spec is None:
        types = ["null"]
    elif isinstance(spec, bool):
        types = ["boolean"]
    elif isinstance(spec, int):
        types = ["integer"]
    elif isinstance(spec, float):
        types = ["number"]
    elif isinstance(spec, list):
        types = ["array"]
    return {"name": name, "types": types, "required": required}


def extract_contract_fields(contract):
    """Support direct maps, JSON Schema objects, and common fields-list wrappers."""
    if isinstance(contract, list):
        fields = []
        for item in contract:
            if isinstance(item, str):
                fields.append(parse_field_spec(item, ""))
            elif isinstance(item, dict):
                name = item.get("name", item.get("field", item.get("key", item.get("id"))))
                if isinstance(name, str) and name:
                    fields.append(parse_field_spec(name, item))
        return fields
    if not isinstance(contract, dict):
        return []
    properties = contract.get("properties")
    if isinstance(properties, dict):
        required_names = set(contract.get("required", [])) if isinstance(contract.get("required"), list) else set()
        fields = []
        for name, spec in properties.items():
            parsed = parse_field_spec(name, spec)
            parsed["required"] = name in required_names
            fields.append(parsed)
        return fields
    wrapped = contract.get("fields")
    if wrapped is not None:
        fields = extract_contract_fields(wrapped)
        if isinstance(contract.get("required"), list):
            required_names = set(contract["required"])
            for field in fields:
                field["required"] = field["name"] in required_names
        return fields
    fields = []
    for name, spec in contract.items():
        if name.startswith("$"):
            continue
        fields.append(parse_field_spec(name, spec))
    return fields


def normalize_type(value):
    text = value.strip().lower()
    aliases = {
        "str": "string",
        "text": "string",
        "path": "string",
        "file": "string",
        "bool": "boolean",
        "int": "integer",
        "float": "number",
        "dict": "object",
        "list": "array",
        "string[]": "array",
        "array<string>": "array",
    }
    return aliases.get(text, text)


def matches_type(value, expected):
    expected = normalize_type(expected)
    if expected in ("", "any", "unknown"):
        return None
    if expected == "string":
        return isinstance(value, str)
    if expected == "boolean":
        return isinstance(value, bool)
    if expected == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if expected == "array":
        return isinstance(value, list)
    if expected == "object":
        return isinstance(value, dict)
    if expected == "null":
        return value is None
    return None


def artifact_path(item):
    if isinstance(item, str):
        return item
    if isinstance(item, dict):
        for key in ("path", "file", "artifact"):
            if isinstance(item.get(key), str):
                return item[key]
    return None


def check_artifacts(result, output_root, issues):
    artifacts = result.get("artifacts")
    if not isinstance(artifacts, list):
        return
    for index, item in enumerate(artifacts):
        raw = artifact_path(item)
        if raw is None:
            add_issue(issues, "error", "artifact_path_missing", f"Artifact {index} has no string path", f"artifacts[{index}]")
            continue
        candidate = Path(raw)
        if candidate.is_absolute():
            add_issue(issues, "error", "artifact_not_relative", f"Artifact path must be relative to output root: {raw}", f"artifacts[{index}]")
            continue
        resolved = (output_root / candidate).resolve()
        try:
            resolved.relative_to(output_root)
        except ValueError:
            add_issue(issues, "error", "artifact_escapes_root", f"Artifact escapes output root: {raw}", f"artifacts[{index}]")
            continue
        if not resolved.is_file():
            add_issue(issues, "error", "artifact_missing", f"Delivered artifact does not exist: {raw}", f"artifacts[{index}]")
        elif resolved.stat().st_size == 0:
            add_issue(issues, "error", "artifact_empty", f"Delivered artifact is empty: {raw}", f"artifacts[{index}]")


def run_audit(case_path, result_path, output_root):
    issues = []
    contract_fields = []
    try:
        case = json.loads(case_path.read_text(encoding="utf-8-sig"))
        result = json.loads(result_path.read_text(encoding="utf-8-sig"))
        if not isinstance(case, dict) or not isinstance(result, dict):
            raise ValueError("case and result JSON roots must be objects")
        output_root = output_root.resolve()
        case_id = case.get("case_id")
        if case_id is None:
            add_issue(issues, "error", "case_id_missing_from_input", "Input case has no case_id")
        elif result.get("case_id") != case_id:
            add_issue(issues, "error", "case_id_mismatch", "Result case_id differs from input", "case_id")
        if "output_contract" not in case:
            add_issue(issues, "error", "output_contract_missing", "Input case has no output_contract")
        else:
            contract_fields = extract_contract_fields(case["output_contract"])
            if not contract_fields and case["output_contract"] not in ({}, []):
                add_issue(issues, "warning", "contract_shape_unrecognized", "No field specifications could be extracted; inspect the original contract manually")
        by_name = {field["name"]: field for field in contract_fields}
        for field in contract_fields:
            name = field["name"]
            if name not in result:
                if field["required"]:
                    add_issue(issues, "error", "contract_field_missing", "Required original output_contract field is missing", name)
                continue
            if not field["types"]:
                add_issue(issues, "warning", "contract_type_unspecified", "Field exists but its contract type needs manual verification", name)
                continue
            checks = [matches_type(result[name], expected) for expected in field["types"]]
            known = [check for check in checks if check is not None]
            if len(known) != len(checks):
                add_issue(issues, "warning", "contract_type_unrecognized", "At least one declared type needs manual verification", name)
            if checks and all(check is False for check in checks):
                add_issue(issues, "error", "contract_type_mismatch", f"Expected type {' or '.join(field['types'])}", name)
        common = {
            "status": ["string"],
            "artifacts": ["array"],
            "sources": ["array"],
            "changes": ["array"],
            "uncertainty": ["array"],
        }
        for name, default_types in common.items():
            if name not in result:
                add_issue(issues, "error", "required_result_field_missing", "Required result field is missing", name)
                continue
            if name not in by_name:
                expected = default_types[0]
                if matches_type(result[name], expected) is False:
                    add_issue(issues, "error", "result_field_type_mismatch", f"Expected {expected}", name)
        if result.get("status") not in ("success", "partial", "failed"):
            add_issue(issues, "error", "invalid_status", "Status must be success, partial, or failed", "status")
        if result.get("status") == "success" and not result.get("artifacts"):
            add_issue(issues, "error", "success_without_artifacts", "Successful result must identify delivered artifacts", "artifacts")
        if result.get("status") == "partial":
            if not result.get("artifacts"):
                add_issue(issues, "error", "partial_without_artifacts", "Partial result must identify a usable artifact", "artifacts")
            if not result.get("uncertainty"):
                add_issue(issues, "error", "partial_without_uncertainty", "Partial result must name its unresolved limits", "uncertainty")
        if result.get("status") in ("success", "partial") and not result.get("sources"):
            add_issue(issues, "error", "sources_missing", "Successful or partial scientific work must identify supporting sources", "sources")
        check_artifacts(result, output_root, issues)
        for index, source in enumerate(result.get("sources", []) if isinstance(result.get("sources"), list) else []):
            if not isinstance(source, dict):
                add_issue(issues, "error", "source_not_structured", "Source must be an object with path, locator, and supported claim", f"sources[{index}]")
                continue
            source_path = next((source.get(key) for key in ("path", "source", "file") if isinstance(source.get(key), str) and source.get(key)), None)
            is_external = isinstance(source_path, str) and source_path.startswith(("http://", "https://", "doi:"))
            if source_path is None:
                add_issue(issues, "error", "source_path_missing", "Source has no real path", f"sources[{index}]")
            elif is_external:
                add_issue(issues, "warning", "external_source_not_checked", "External source requires retrieval/evidence verification", f"sources[{index}]")
            else:
                candidate = Path(source_path)
                if not candidate.is_absolute():
                    candidate = case_path.parent / candidate
                if not candidate.is_file():
                    add_issue(issues, "error", "source_path_not_found", "Local source path does not exist", f"sources[{index}]")
            locator = next((source.get(key) for key in ("locator", "page", "section", "line") if key in source), None)
            if locator is None or locator == "" or locator == [] or locator == {}:
                add_issue(issues, "warning" if is_external else "error", "source_locator_missing", "Source has no nonempty page/section/line locator", f"sources[{index}]")
            if not any(isinstance(source.get(key), str) and source.get(key).strip() for key in ("claim", "edit", "supports", "supported_claim")):
                add_issue(issues, "error", "source_claim_missing", "Source does not identify the claim or edit it supports", f"sources[{index}]")
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
        add_issue(issues, "error", "audit_input_failure", str(exc))
    errors = sum(issue["severity"] == "error" for issue in issues)
    warnings = sum(issue["severity"] == "warning" for issue in issues)
    return {
        "audit_version": AUDIT_VERSION,
        "audit_kind": "case_result_contract_audit",
        "status": "issues" if errors else "pass",
        "summary": {"errors": errors, "warnings": warnings, "contract_fields": len(contract_fields)},
        "contract_fields": contract_fields,
        "issues": issues,
        "limitations": [
            "Field existence, declared JSON-compatible types, and artifact paths are checked mechanically.",
            "Scientific correctness, source support, visual quality, and unrecognized contract semantics require Agent inspection.",
        ],
    }


def parse_args(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", required=True)
    parser.add_argument("--result", required=True)
    parser.add_argument("--output-root", required=True)
    parser.add_argument("--report", required=True)
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    report_path = Path(args.report)
    report = run_audit(Path(args.case), Path(args.result), Path(args.output_root))
    try:
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    except OSError as exc:
        print(f"contract_audit: {exc}", file=sys.stderr)
        return 1
    print(f"contract_audit status={report['status']} errors={report['summary']['errors']} warnings={report['summary']['warnings']}")
    return 2 if report["summary"]["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())
