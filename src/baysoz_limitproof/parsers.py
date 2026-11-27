"""Baysöz Labs <baysozlabs@proton.me> — offline evidence collection and parsing."""

import json
from pathlib import Path
import re
from typing import Any

import yaml

from .errors import InputError
from .model import Bundle, Configured, Declared, Enforced, Policy, Workload, merge_workloads
from .units import parse_cpu_millis, parse_cpu_quota_millis, parse_memory_bytes, parse_nano_cpus

MAX_FILE_BYTES = 8 * 1024 * 1024
MAX_YAML_NODES = 50_000
_KINDS = frozenset({"Pod", "Deployment", "StatefulSet", "DaemonSet", "Job", "CronJob", "ReplicaSet"})
_CONTAINER_KEYS = ("containers", "initContainers", "ephemeralContainers")
_CGROUP_MAP = re.compile(r"^([^=]+)=(.+)$")


class _BoundedSafeLoader(yaml.SafeLoader):
    def __init__(self, stream: Any) -> None:
        super().__init__(stream)
        self._node_budget = MAX_YAML_NODES

    def compose_node(self, parent: Any, index: Any) -> yaml.Node:
        if isinstance(self.peek_event(), yaml.AliasEvent):
            raise InputError("YAML aliases are not accepted in evidence files")
        if self._node_budget <= 0:
            raise InputError("YAML node budget exceeded; refusing oversized evidence")
        self._node_budget -= 1
        return super().compose_node(parent, index)

    def construct_mapping(self, node: yaml.Node, deep: bool = False) -> dict[Any, Any]:
        seen: set[str] = set()
        for key_node, _ in node.value:
            if isinstance(key_node, yaml.ScalarNode):
                key = str(key_node.value)
                if key in seen:
                    raise InputError(f"duplicate YAML mapping key {key!r}")
                seen.add(key)
        return super().construct_mapping(node, deep=deep)


def _reject_constant(value: str) -> Any:
    raise InputError(f"JSON constant {value!r} is not valid evidence")


def _no_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise InputError(f"duplicate JSON key {key!r}")
        result[key] = value
    return result


def _read_text(path: str | Path, label: str) -> str:
    source = Path(path)
    try:
        payload = source.read_bytes()
    except OSError as exc:
        raise InputError(f"{label}: cannot read {source}: {exc.strerror}") from exc
    if len(payload) > MAX_FILE_BYTES:
        raise InputError(f"{label}: {source} exceeds {MAX_FILE_BYTES} bytes")
    try:
        return payload.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise InputError(f"{label}: {source} is not UTF-8") from exc


def _read_optional_text(path: str | Path, label: str) -> str:
    candidate = Path(path)
    if not candidate.is_file():
        return ""
    return _read_text(candidate, label)


def load_document(path: str | Path) -> Any:
    """Read a strict JSON or bounded YAML document from a local path."""
    text = _read_text(path, "document")
    suffix = Path(path).suffix.lower()
    if suffix == ".json":
        try:
            return json.loads(
                text, parse_constant=_reject_constant, object_pairs_hook=_no_duplicate_keys
            )
        except json.JSONDecodeError as exc:
            raise InputError(f"{path}: invalid JSON at line {exc.lineno}: {exc.msg}") from exc
    if suffix in {".yaml", ".yml"}:
        return [item[0] for item in load_yaml_documents(path)]
    raise InputError(f"{path}: expected .json, .yaml or .yml evidence file")


def load_yaml_documents(path: str | Path) -> list[tuple[Any, yaml.Node]]:
    """Read a bounded YAML stream while retaining source nodes for line-accurate findings."""
    text = _read_text(path, "document")
    documents = list(yaml.compose_all(text, Loader=_BoundedSafeLoader))
    if len(documents) > 256:
        raise InputError(f"{path}: too many YAML documents")
    constructor = _BoundedSafeLoader("")
    return [(constructor.construct_document(node), node) for node in documents]


def _child(node: Any, key: str) -> Any:
    if not isinstance(node, yaml.MappingNode):
        return None
    for key_node, value_node in node.value:
        if isinstance(key_node, yaml.ScalarNode) and key_node.value == key:
            return value_node
    return None


def _find_mapping(node: Any, key: str, depth: int = 0) -> Any:
    if depth > 32 or not isinstance(node, yaml.Node):
        return None
    found = _child(node, key)
    if found is not None:
        return found
    children: list[Any] = []
    if isinstance(node, yaml.MappingNode):
        children = [value for _, value in node.value]
    elif isinstance(node, yaml.SequenceNode):
        children = list(node.value)
    for child in children:
        result = _find_mapping(child, key, depth + 1)
        if result is not None:
            return result
    return None


def _node_line(node: Any, key: str) -> int | None:
    target = _find_mapping(node, key)
    if isinstance(target, yaml.SequenceNode) and target.value:
        return target.value[0].start_mark.line + 1
    if isinstance(target, yaml.Node):
        return target.start_mark.line + 1
    return None


def _quantity(mapping: Any, key: str, parser: Any, label: str) -> int | None:
    if not isinstance(mapping, dict):
        return None
    return parser(mapping.get(key), label) if mapping.get(key) is not None else None


def _nested(value: Any, *keys: str) -> Any:
    current = value
    for key in keys:
        if not isinstance(current, dict):
            return None
        current = current.get(key)
    return current


def _container_specs(data: Any) -> Any:
    if not isinstance(data, dict):
        return None
    kind = data.get("kind")
    if kind == "Pod":
        spec = _nested(data, "spec")
    elif kind == "CronJob":
        spec = _nested(data, "spec", "jobTemplate", "spec", "template", "spec")
    elif kind in {"Deployment", "StatefulSet", "DaemonSet", "ReplicaSet", "Job"}:
        spec = _nested(data, "spec", "template", "spec")
    else:
        spec = None
    return spec if isinstance(spec, dict) else None


def parse_kubernetes(path: str | Path) -> list[Workload]:
    """Extract declared CPU/memory limits and in-place resize status from workload manifests."""
    documents = load_yaml_documents(path)
    results: list[Workload] = []
    for index, (data, node) in enumerate(documents):
        if not isinstance(data, dict) or data.get("kind") not in _KINDS:
            continue
        name = data.get("metadata", {}).get("name") if isinstance(data.get("metadata"), dict) else None
        prefix = f"k8s/{name}" if name else f"k8s/doc{index}"
        spec = _container_specs(data)
        if spec is None:
            continue
        statuses: dict[str, Any] = {}
        status = data.get("status")
        if isinstance(status, dict):
            for item in status.get("containerStatuses", []) or []:
                if isinstance(item, dict) and isinstance(item.get("name"), str):
                    statuses[item["name"]] = item.get("resources", {})
        for container_key in _CONTAINER_KEYS:
            containers = spec.get(container_key)
            if not isinstance(containers, list):
                continue
            for container in containers:
                if not isinstance(container, dict):
                    raise InputError(f"{path}: container entries must be objects")
                container_name = container.get("name")
                if not isinstance(container_name, str) or not container_name:
                    raise InputError(f"{path}: container name is required")
                resources = container.get("resources", {}) if isinstance(container.get("resources"), dict) else {}
                limits = resources.get("limits", {})
                requests = resources.get("requests", {})
                line = _node_line(node, container_key) or (node.start_mark.line + 1)
                status_resources = statuses.get(container_name, {})
                status_limits = status_resources.get("limits", {}) if isinstance(status_resources, dict) else {}
                declared = Declared(
                    cpu_millis=_quantity(limits, "cpu", parse_cpu_millis, f"{prefix}/{container_name}.limits.cpu"),
                    memory_bytes=_quantity(
                        limits, "memory", parse_memory_bytes, f"{prefix}/{container_name}.limits.memory"
                    ),
                    cpu_request_millis=_quantity(
                        requests, "cpu", parse_cpu_millis, f"{prefix}/{container_name}.requests.cpu"
                    ),
                    memory_request_bytes=_quantity(
                        requests, "memory", parse_memory_bytes, f"{prefix}/{container_name}.requests.memory"
                    ),
                    pids_limit=None,
                    status_cpu_millis=_quantity(
                        status_limits, "cpu", parse_cpu_millis, f"{prefix}/{container_name}.status.cpu"
                    ),
                    status_memory_bytes=_quantity(
                        status_limits, "memory", parse_memory_bytes, f"{prefix}/{container_name}.status.memory"
                    ),
                    source=f"{path}:{line}",
                )
                results.append(Workload(id=f"{prefix}/{container_name}", declared=declared))
    return results


def parse_compose(path: str | Path) -> list[Workload]:
    """Extract Compose declared limits from deploy.resources.limits and legacy keys."""
    data = load_document(path)
    if isinstance(data, list) and len(data) == 1:
        data = data[0]
    if not isinstance(data, dict) or not isinstance(data.get("services"), dict):
        raise InputError(f"{path}: expected a Compose document with a services mapping")
    results: list[Workload] = []
    for name, service in data["services"].items():
        if not isinstance(service, dict):
            raise InputError(f"{path}: service {name!r} must be an object")
        deploy = service.get("deploy", {})
        limits = deploy.get("resources", {}).get("limits", {}) if isinstance(deploy, dict) else {}
        if not isinstance(limits, dict):
            limits = {}
        cpu_value = limits.get("cpus", service.get("cpus"))
        memory_value = limits.get("memory", service.get("mem_limit"))
        pids = service.get("pids_limit")
        if pids is not None and (isinstance(pids, bool) or not isinstance(pids, int) or pids < 0):
            raise InputError(f"{path}: service {name!r} pids_limit must be a non-negative integer")
        results.append(
            Workload(
                id=f"compose/{name}",
                declared=Declared(
                    cpu_millis=parse_cpu_millis(cpu_value, f"compose/{name}.cpus"),
                    memory_bytes=parse_memory_bytes(memory_value, f"compose/{name}.memory"),
                    pids_limit=pids,
                    source=str(path),
                ),
            )
        )
    return results


def parse_inspect(path: str | Path) -> list[Workload]:
    """Extract configured limits from docker inspect HostConfig JSON."""
    data = load_document(path)
    if isinstance(data, list) and len(data) == 1:
        data = data[0]
    objects = data if isinstance(data, list) else [data]
    results: list[Workload] = []
    for item in objects:
        if not isinstance(item, dict):
            raise InputError(f"{path}: inspect entries must be objects")
        raw_name = item.get("Name") or item.get("Id") or item.get("id")
        name = str(raw_name).lstrip("/") if raw_name else "unnamed"
        host = item.get("HostConfig", {})
        if not isinstance(host, dict):
            raise InputError(f"{path}: HostConfig must be an object for {name!r}")
        nano = host.get("NanoCpus") or None
        quota = host.get("CpuQuota") or None
        period = host.get("CpuPeriod") or None
        if nano is not None:
            cpu_millis = parse_nano_cpus(nano, f"docker/{name}.NanoCpus")
        elif quota is not None and period is not None:
            cpu_millis = parse_cpu_quota_millis(quota, period, f"docker/{name}.CpuQuota")
        else:
            cpu_millis = None
        memory = host.get("Memory") or None
        reservation = host.get("MemoryReservation") or None
        pids = host.get("PidsLimit")
        if pids is not None and (isinstance(pids, bool) or not isinstance(pids, int)):
            raise InputError(f"{path}: PidsLimit must be an integer for {name!r}")
        if pids is not None and pids < 0:
            pids = None
        results.append(
            Workload(
                id=f"docker/{name}",
                configured=Configured(
                    cpu_millis=cpu_millis,
                    memory_bytes=parse_memory_bytes(memory, f"docker/{name}.Memory"),
                    memory_reservation_bytes=parse_memory_bytes(
                        reservation, f"docker/{name}.MemoryReservation"
                    ),
                    pids_limit=None if pids is None else int(pids),
                    cpu_quota=quota if isinstance(quota, int) else None,
                    cpu_period=period if isinstance(period, int) else None,
                    source=str(path),
                ),
            )
        )
    return results


def _cgroup_integer(text: str, label: str) -> int | None:
    value = text.strip()
    if value == "max" or value == "":
        return None
    if not value.isdigit():
        raise InputError(f"{label}: expected 'max' or a non-negative integer, got {value!r}")
    return int(value)


def _key_values(text: str, label: str) -> dict[str, int]:
    result: dict[str, int] = {}
    for line in text.splitlines():
        parts = line.split()
        if len(parts) != 2 or not parts[1].isdigit():
            raise InputError(f"{label}: malformed counter line {line!r}")
        result[parts[0]] = int(parts[1])
    return result


def read_cgroup(path: str | Path, source: str | None = None) -> Enforced:
    """Read enforced cgroup v2 limit files and cumulative counters from a directory."""
    root = Path(path)
    if not root.is_dir():
        raise InputError(f"cgroup path {root} is not a directory")
    cpu_max_text = _read_text(root / "cpu.max", "cpu.max").split()
    if len(cpu_max_text) != 2:
        raise InputError(f"{root}/cpu.max: expected '<quota> <period>' or 'max <period>'")
    period = _cgroup_integer(cpu_max_text[1], f"{root}/cpu.max.period")
    if period is None or period <= 0:
        raise InputError(f"{root}/cpu.max: invalid period")
    stat = _key_values(_read_optional_text(root / "cpu.stat", "cpu.stat"), f"{root}/cpu.stat")
    events = _key_values(_read_optional_text(root / "memory.events", "memory.events"), f"{root}/memory.events")
    return Enforced(
        cpu_quota=_cgroup_integer(cpu_max_text[0], f"{root}/cpu.max.quota"),
        cpu_period=period,
        memory_max=_cgroup_integer(_read_text(root / "memory.max", "memory.max"), f"{root}/memory.max"),
        memory_high=_cgroup_integer(
            _read_optional_text(root / "memory.high", "memory.high"), f"{root}/memory.high"
        ),
        memory_low=_cgroup_integer(
            _read_optional_text(root / "memory.low", "memory.low"), f"{root}/memory.low"
        ),
        pids_max=_cgroup_integer(_read_optional_text(root / "pids.max", "pids.max"), f"{root}/pids.max"),
        nr_periods=stat.get("nr_periods"),
        nr_throttled=stat.get("nr_throttled"),
        throttled_usec=stat.get("throttled_usec"),
        oom_kill=events.get("oom_kill"),
        max_events=events.get("max"),
        high_events=events.get("high"),
        source=source or str(root),
    )


def parse_cgroup_assignment(value: str) -> tuple[str, str]:
    match = _CGROUP_MAP.fullmatch(value)
    if match is None:
        raise InputError(f"--cgroup expects WORKLOAD_ID=PATH, got {value!r}")
    return match.group(1).strip(), match.group(2).strip()


def collect_bundle(
    manifests: list[str],
    composes: list[str],
    inspects: list[str],
    cgroups: list[str],
    policy_data: Any,
) -> Bundle:
    """Merge offline collector sources into one normalized evidence bundle."""
    collected: dict[str, Workload] = {}

    def absorb(items: list[Workload]) -> None:
        for item in items:
            collected[item.id] = merge_workloads(collected[item.id], item) if item.id in collected else item

    for path in manifests:
        absorb(parse_kubernetes(path))
    for path in composes:
        absorb(parse_compose(path))
    for path in inspects:
        absorb(parse_inspect(path))
    for assignment in cgroups:
        identifier, path = parse_cgroup_assignment(assignment)
        absorb([Workload(id=identifier, enforced=read_cgroup(path, source=path))])
    if not collected:
        raise InputError("collector found no workloads; supply --manifest, --compose, --inspect or --cgroup")
    policy = Policy.from_dict(policy_data)
    return Bundle(policy=policy, workloads=tuple(collected[key] for key in sorted(collected)))


__all__ = [
    "MAX_FILE_BYTES",
    "collect_bundle",
    "load_document",
    "load_yaml_documents",
    "parse_cgroup_assignment",
    "parse_compose",
    "parse_inspect",
    "parse_kubernetes",
    "read_cgroup",
]
