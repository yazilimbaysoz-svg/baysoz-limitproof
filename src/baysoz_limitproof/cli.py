"""Baysöz Labs <baysozlabs@proton.me> — command line entry point."""

import argparse
import json
from pathlib import Path
import sys
from typing import Any, Sequence

from . import ATTRIBUTION, __version__
from .engine import analyze
from .errors import InputError
from .model import Bundle
from .parsers import collect_bundle, load_document
from .render import render_json, render_rules, render_sarif, render_text, summarize

_FORMATS = ("text", "json", "sarif")


def _unwrap(document: Any, label: str) -> Any:
    if isinstance(document, list) and len(document) == 1:
        return document[0]
    if isinstance(document, list):
        raise InputError(f"{label}: expected exactly one document")
    return document


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="limitproof",
        description="Prove that declared container resource limits are actually enforced by cgroup v2.",
        epilog=f"Maintained by {ATTRIBUTION}. Offline by design; no network calls or services.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"baysoz-limitproof {__version__} — {ATTRIBUTION}",
    )
    subparsers = parser.add_subparsers(dest="command", metavar="COMMAND")

    scan = subparsers.add_parser(
        "scan",
        help="evaluate a normalized evidence bundle",
        description=f"Evaluate a normalized evidence bundle. {ATTRIBUTION}",
        epilog=f"{ATTRIBUTION}",
    )
    scan.add_argument("bundle", help="path to a .json, .yaml or .yml evidence bundle")
    scan.add_argument("--format", choices=_FORMATS, default="text", help="report format")
    scan.add_argument("--out", help="write the report to a file instead of stdout")
    scan.add_argument(
        "--fail-on",
        choices=("error", "warning", "none"),
        default="error",
        help="minimum finding severity that produces exit code 1",
    )

    collect = subparsers.add_parser(
        "collect",
        help="build a bundle from Kubernetes, Compose, docker inspect and cgroup files",
        description=f"Build a normalized bundle from offline evidence. {ATTRIBUTION}",
        epilog=f"{ATTRIBUTION}",
    )
    collect.add_argument("--manifest", action="append", default=[], help="Kubernetes YAML manifest (repeatable)")
    collect.add_argument("--compose", action="append", default=[], help="Docker Compose YAML (repeatable)")
    collect.add_argument("--inspect", action="append", default=[], help="docker inspect JSON (repeatable)")
    collect.add_argument(
        "--cgroup",
        action="append",
        default=[],
        help="WORKLOAD_ID=PATH to a cgroup v2 directory (repeatable)",
    )
    collect.add_argument("--policy", help="optional JSON/YAML policy overrides")
    collect.add_argument("--out", help="write the bundle JSON to a file instead of stdout")

    rules = subparsers.add_parser(
        "rules",
        help="list deterministic rule identifiers and remediations",
        description=f"List deterministic rule identifiers and remediations. {ATTRIBUTION}",
        epilog=f"{ATTRIBUTION}",
    )
    rules.add_argument("--format", choices=("text", "json"), default="text")
    rules.add_argument("--out", help="write the rules listing to a file instead of stdout")
    return parser


def _write(path: str, content: str) -> None:
    try:
        Path(path).write_text(content, encoding="utf-8")
    except OSError as exc:
        raise InputError(f"cannot write {path}: {exc.strerror}") from exc


def _render(format_name: str, findings: Any, workload_count: int) -> str:
    if format_name == "json":
        return render_json(findings, workload_count)
    if format_name == "sarif":
        return render_sarif(findings, workload_count)
    return render_text(findings, workload_count)


def main(argv: Sequence[str] | None = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    if args.command is None:
        parser.print_help()
        return 2
    try:
        if args.command == "rules":
            report = render_rules(args.format == "json")
            if getattr(args, "out", None):
                _write(args.out, report)
                print(f"Wrote rules to {args.out} — {ATTRIBUTION}")
            else:
                sys.stdout.write(report)
            return 0
        if args.command == "collect":
            policy_data: Any = {}
            if args.policy is not None:
                policy_data = _unwrap(load_document(args.policy), "policy")
            bundle = collect_bundle(args.manifest, args.compose, args.inspect, args.cgroup, policy_data)
            content = json.dumps(bundle.as_dict(), indent=2, sort_keys=True, ensure_ascii=False) + "\n"
            if args.out:
                _write(args.out, content)
                print(f"Wrote bundle with {len(bundle.workloads)} workload(s) to {args.out} — {ATTRIBUTION}")
            else:
                sys.stdout.write(content)
            return 0
        document = _unwrap(load_document(args.bundle), "bundle")
        bundle = Bundle.from_dict(document)
        findings = analyze(bundle)
        report = _render(args.format, findings, len(bundle.workloads))
        if args.out:
            _write(args.out, report)
            summary = summarize(findings, len(bundle.workloads))
            print(
                f"Wrote {args.format} report to {args.out}: "
                f"{summary['findings']} finding(s), {summary['errors']} error(s) — {ATTRIBUTION}"
            )
        else:
            sys.stdout.write(report)
        if args.fail_on == "none":
            return 0
        if args.fail_on == "warning" and findings:
            return 1
        if any(item.severity == "error" for item in findings):
            return 1
        return 0
    except InputError as exc:
        print(f"error: {exc} — {ATTRIBUTION}", file=sys.stderr)
        return 2


__all__ = ["main"]
