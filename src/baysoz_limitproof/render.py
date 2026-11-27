"""Baysöz Labs <baysozlabs@proton.me> — deterministic text, JSON and SARIF renderers."""

from typing import Any

from . import ATTRIBUTION, __version__
from .engine import RULES
from .model import Finding

_LEVEL = {"error": "error", "warning": "warning"}
_REPOSITORY = "https://github.com/yazilimbaysoz-svg/baysoz-limitproof"
_SARIF_SCHEMA = "https://json.schemastore.org/sarif-2.1.0.json"


def summarize(findings: tuple[Finding, ...], workload_count: int) -> dict[str, int]:
    return {
        "workloads": workload_count,
        "findings": len(findings),
        "errors": sum(1 for item in findings if item.severity == "error"),
        "warnings": sum(1 for item in findings if item.severity == "warning"),
    }


def _location(source: str | None) -> dict[str, Any] | None:
    if not source:
        return None
    head, separator, tail = source.rpartition(":")
    if separator and tail.isdigit():
        return {
            "physicalLocation": {
                "artifactLocation": {"uri": head},
                "region": {"startLine": int(tail)},
            }
        }
    return {"physicalLocation": {"artifactLocation": {"uri": source}}}


def render_text(findings: tuple[Finding, ...], workload_count: int) -> str:
    summary = summarize(findings, workload_count)
    lines = [
        f"baysoz-limitproof {__version__} — {ATTRIBUTION}",
        (
            f"Scan complete: {summary['workloads']} workload(s), "
            f"{summary['findings']} finding(s) "
            f"({summary['errors']} error, {summary['warnings']} warning)"
        ),
    ]
    for item in findings:
        lines.append(f"{item.rule_id} {item.severity:<7} {item.workload_id}: {item.message}")
        lines.append(f"  expected: {item.expected}")
        lines.append(f"  actual:   {item.actual}")
        if item.source:
            lines.append(f"  source:   {item.source}")
    if not findings:
        lines.append("PASS: declared, configured and enforced limits agree under the active policy.")
    return "\n".join(lines) + "\n"


def render_json(findings: tuple[Finding, ...], workload_count: int) -> str:
    import json

    payload: dict[str, Any] = {
        "tool": "baysoz-limitproof",
        "version": __version__,
        "attribution": ATTRIBUTION,
        "summary": summarize(findings, workload_count),
        "findings": [item.as_dict() for item in findings],
    }
    return json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def render_sarif(findings: tuple[Finding, ...], workload_count: int) -> str:
    import json

    rules = [
        {
            "id": rule_id,
            "name": rule_id.replace("-", "_"),
            "shortDescription": {"text": metadata["title"]},
            "fullDescription": {"text": metadata["remediation"]},
            "defaultConfiguration": {"level": _LEVEL[metadata["severity"]]},
        }
        for rule_id, metadata in sorted(RULES.items())
    ]
    results: list[dict[str, Any]] = []
    for item in findings:
        result: dict[str, Any] = {
            "ruleId": item.rule_id,
            "level": _LEVEL[item.severity],
            "message": {"text": f"{item.workload_id}: {item.message}"},
            "properties": {
                "workload": item.workload_id,
                "expected": item.expected,
                "actual": item.actual,
                "attribution": ATTRIBUTION,
            },
        }
        location = _location(item.source)
        if location is not None:
            result["locations"] = [location]
        results.append(result)
    payload = {
        "$schema": _SARIF_SCHEMA,
        "version": "2.1.0",
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": "baysoz-limitproof",
                        "version": __version__,
                        "organization": ATTRIBUTION,
                        "informationUri": _REPOSITORY,
                        "rules": rules,
                    }
                },
                "results": results,
                "properties": {
                    "attribution": ATTRIBUTION,
                    "summary": summarize(findings, workload_count),
                },
            }
        ],
    }
    return json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def render_rules(as_json: bool) -> str:
    if as_json:
        import json

        payload = {
            "attribution": ATTRIBUTION,
            "rules": [
                {"id": rule_id, **metadata} for rule_id, metadata in sorted(RULES.items())
            ],
        }
        return json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    lines = [f"baysoz-limitproof rules — {ATTRIBUTION}"]
    for rule_id, metadata in sorted(RULES.items()):
        lines.append(
            f"{rule_id} [{metadata['severity']}] {metadata['title']} — {metadata['remediation']}"
        )
    return "\n".join(lines) + "\n"


__all__ = ["render_json", "render_rules", "render_sarif", "render_text", "summarize"]
