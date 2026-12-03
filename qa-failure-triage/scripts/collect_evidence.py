"""Build a compact, sanitized evidence package from JUnit XML and logs."""

from __future__ import annotations

import argparse
import json
import os
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


MAX_FAILURE_DETAILS = 6_000
MAX_LOG_CHARS = 12_000

SECRET_PATTERNS = (
    re.compile(r"(?i)(authorization\s*[:=]\s*bearer\s+)[^\s\"']+"),
    re.compile(
        r'(?i)(["\']?(?:token|password|secret|api[_-]?key)["\']?\s*[:=]\s*)'
        r'(["\']?)[^\s,}\"\']+\2'
    ),
)


def redact_secrets(value: str) -> str:
    sanitized = value
    for pattern in SECRET_PATTERNS:
        sanitized = pattern.sub(r"\1[REDACTED]", sanitized)
    return sanitized


def failure_payload(node: ET.Element | None) -> dict[str, str] | None:
    if node is None:
        return None
    return {
        "type": node.attrib.get("type", "unknown"),
        "message": redact_secrets(node.attrib.get("message", ""))[:1_000],
        "details": redact_secrets((node.text or "").strip())[:MAX_FAILURE_DETAILS],
    }


def parse_junit(path: Path) -> dict[str, Any]:
    root = ET.parse(path).getroot()
    cases: list[dict[str, Any]] = []

    for case in root.iter("testcase"):
        failure = failure_payload(case.find("failure"))
        error = failure_payload(case.find("error"))
        skipped = case.find("skipped") is not None
        outcome = "passed"
        problem = None
        if failure is not None:
            outcome, problem = "failed", failure
        elif error is not None:
            outcome, problem = "error", error
        elif skipped:
            outcome = "skipped"

        cases.append(
            {
                "id": "::".join(
                    part
                    for part in (case.attrib.get("classname"), case.attrib.get("name"))
                    if part
                ),
                "name": case.attrib.get("name", "unknown"),
                "classname": case.attrib.get("classname", ""),
                "file": case.attrib.get("file", ""),
                "line": case.attrib.get("line", ""),
                "duration_seconds": float(case.attrib.get("time", 0) or 0),
                "outcome": outcome,
                "problem": problem,
            }
        )

    return {
        "counts": {
            "total": len(cases),
            "passed": sum(case["outcome"] == "passed" for case in cases),
            "failed": sum(case["outcome"] == "failed" for case in cases),
            "errors": sum(case["outcome"] == "error" for case in cases),
            "skipped": sum(case["outcome"] == "skipped" for case in cases),
        },
        "problems": [case for case in cases if case["outcome"] in {"failed", "error"}],
        "skipped": [case["id"] for case in cases if case["outcome"] == "skipped"],
    }


def merge_results(results: list[dict[str, Any]]) -> dict[str, Any]:
    merged = {
        "counts": {"total": 0, "passed": 0, "failed": 0, "errors": 0, "skipped": 0},
        "problems": [],
        "skipped": [],
    }
    seen_problems: set[str] = set()
    for result in results:
        for key in merged["counts"]:
            merged["counts"][key] += int(result.get("counts", {}).get(key, 0))
        for problem in result.get("problems", []):
            identity = str(problem.get("id") or problem.get("name"))
            if identity not in seen_problems:
                merged["problems"].append(problem)
                seen_problems.add(identity)
        merged["skipped"].extend(result.get("skipped", []))
    return merged


def parse_allure_results(root: Path) -> dict[str, Any] | None:
    raw_results = list(root.rglob("*-result.json"))
    report_cases = list(root.rglob("data/test-cases/*.json")) if not raw_results else []
    paths = raw_results or report_cases
    if not paths:
        return None

    cases: list[dict[str, Any]] = []
    for path in paths:
        try:
            data = json.loads(path.read_text(encoding="utf-8", errors="replace"))
        except (json.JSONDecodeError, OSError):
            continue
        status = str(data.get("status", "unknown")).lower()
        if status == "passed":
            outcome = "passed"
        elif status == "skipped":
            outcome = "skipped"
        elif status == "broken":
            outcome = "error"
        else:
            outcome = "failed"
        details = data.get("statusDetails") or {}
        cases.append(
            {
                "id": data.get("fullName") or data.get("uid") or data.get("uuid") or path.stem,
                "name": data.get("name", path.stem),
                "classname": data.get("fullName", ""),
                "file": str(path),
                "line": "",
                "duration_seconds": max(
                    0.0,
                    (float(data.get("stop", 0) or 0) - float(data.get("start", 0) or 0)) / 1000,
                ),
                "outcome": outcome,
                "problem": None
                if outcome in {"passed", "skipped"}
                else {
                    "type": "AllureStatus",
                    "message": redact_secrets(str(details.get("message", "")))[:1_000],
                    "details": redact_secrets(str(details.get("trace", "")))[:MAX_FAILURE_DETAILS],
                },
            }
        )

    return {
        "counts": {
            "total": len(cases),
            "passed": sum(case["outcome"] == "passed" for case in cases),
            "failed": sum(case["outcome"] == "failed" for case in cases),
            "errors": sum(case["outcome"] == "error" for case in cases),
            "skipped": sum(case["outcome"] == "skipped" for case in cases),
        },
        "problems": [case for case in cases if case["outcome"] in {"failed", "error"}],
        "skipped": [case["id"] for case in cases if case["outcome"] == "skipped"],
    }


def discover_junit(root: Path, errors: list[str]) -> list[dict[str, Any]]:
    results = []
    for path in root.rglob("*.xml"):
        try:
            xml_root = ET.parse(path).getroot()
            if xml_root.tag.split("}")[-1] not in {"testsuite", "testsuites"}:
                continue
            results.append(parse_junit(path))
        except (ET.ParseError, OSError, ValueError) as exc:
            errors.append(f"Could not inspect XML {path}: {exc}")
    return results


def read_log_tail(path: Path) -> dict[str, str]:
    text = path.read_text(encoding="utf-8", errors="replace")
    return {"name": path.name, "tail": redact_secrets(text[-MAX_LOG_CHARS:])}


def collect(args: argparse.Namespace) -> dict[str, Any]:
    errors: list[str] = []
    result_sets: list[dict[str, Any]] = []
    artifact_sources: list[str] = []

    if args.junit:
        junit = Path(args.junit)
        if junit.exists():
            try:
                result_sets.append(parse_junit(junit))
                artifact_sources.append(str(junit))
            except (ET.ParseError, OSError, ValueError) as exc:
                errors.append(f"Could not parse JUnit {junit}: {exc}")
        else:
            errors.append(f"JUnit file not found: {junit}")

    log_paths = [Path(raw_path) for raw_path in args.log]
    for raw_root in args.artifact_dir:
        root = Path(raw_root)
        if not root.exists():
            errors.append(f"Artifact directory not found: {root}")
            continue
        junit_results = discover_junit(root, errors)
        if junit_results:
            result_sets.extend(junit_results)
            artifact_sources.append(f"JUnit under {root}")
        else:
            allure = parse_allure_results(root)
            if allure is not None:
                result_sets.append(allure)
                artifact_sources.append(f"Allure under {root}")
        discovered_logs = [
            path
            for pattern in ("*.log", "*.txt", "*.out")
            for path in root.rglob(pattern)
            if path.is_file()
        ]
        log_paths.extend(discovered_logs[:20])

    test_results = merge_results(result_sets)
    logs = []
    seen_logs: set[Path] = set()
    for path in log_paths:
        path = path.resolve()
        if path in seen_logs:
            continue
        seen_logs.add(path)
        if path.exists():
            logs.append(read_log_tail(path))
        else:
            errors.append(f"Log file not found: {path}")

    return {
        "schema_version": 1,
        "generated_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "suite": args.suite,
        "ci": {
            "repository": os.getenv("GITHUB_REPOSITORY", "local"),
            "sha": os.getenv("GITHUB_SHA", "local"),
            "ref": os.getenv("GITHUB_REF", "local"),
            "run_id": os.getenv("GITHUB_RUN_ID", "local"),
        },
        "test_results": test_results,
        "logs": logs,
        "artifact_sources": artifact_sources,
        "collection_errors": errors,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--suite", default="unknown")
    parser.add_argument("--junit")
    parser.add_argument("--log", action="append", default=[])
    parser.add_argument(
        "--artifact-dir",
        action="append",
        default=[],
        help="Extracted GitHub Actions artifact directory; may be repeated",
    )
    parser.add_argument("--output", required=True)
    args = parser.parse_args()

    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    context = collect(args)
    output.write_text(
        json.dumps(context, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(context["test_results"]["counts"], ensure_ascii=False))
    print(f"Evidence: {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
