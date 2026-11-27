"""Baysöz Labs <baysozlabs@proton.me> — validated evidence model."""

from dataclasses import asdict, dataclass, fields
from decimal import Decimal
from typing import Any

from .errors import InputError
from .units import as_decimal

ATTRIBUTION = "Baysöz Labs <baysozlabs@proton.me>"
_SCHEMA_NAMES = frozenset({"baysöz-limitproof/v1", "baysoz-limitproof/v1"})
_QOS = frozenset({"Guaranteed", "Burstable", "BestEffort"})


def _mapping(value: Any, label: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError(f"{label}: expected an object")
    return value


def _keys(value: dict[str, Any], allowed: frozenset[str], label: str) -> None:
    unknown = sorted(set(value) - allowed)
    if unknown:
        raise InputError(f"{label}: unknown field(s): {', '.join(unknown)}")


def _optional_int(value: Any, label: str) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int):
        raise InputError(f"{label}: expected an integer")
    if value < 0:
        raise InputError(f"{label}: negative value is not allowed")
    return value


def _optional_str(value: Any, label: str) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip():
        raise InputError(f"{label}: expected a non-empty string")
    return value


@dataclass(frozen=True, slots=True)
class Policy:
    cpu_tolerance_percent: Decimal = Decimal("5")
    memory_tolerance_bytes: int = 0
    min_throttle_periods: int = 100
    throttle_ratio_threshold: Decimal = Decimal("0.05")
    require_cgroup_evidence: bool = True
    fail_on_oom_kill: bool = True
    require_pids_limit: bool = False
    memory_throttling_factor: Decimal | None = None

    @classmethod
    def from_dict(cls, value: Any) -> "Policy":
        raw = _mapping(value, "policy")
        allowed = frozenset(item.name for item in fields(cls))
        _keys(raw, allowed, "policy")
        kwargs: dict[str, Any] = {}
        for name in ("cpu_tolerance_percent", "throttle_ratio_threshold"):
            kwargs[name] = as_decimal(raw[name], f"policy.{name}") if name in raw else getattr(cls(), name)
        factor = raw.get("memory_throttling_factor")
        kwargs["memory_throttling_factor"] = (
            as_decimal(factor, "policy.memory_throttling_factor") if factor is not None else None
        )
        if factor is not None and kwargs["memory_throttling_factor"] > 1:
            raise InputError("policy.memory_throttling_factor: must be between 0 and 1")
        for name in ("memory_tolerance_bytes", "min_throttle_periods"):
            candidate = raw.get(name)
            if candidate is not None and (isinstance(candidate, bool) or not isinstance(candidate, int)):
                raise InputError(f"policy.{name}: expected an integer")
            if candidate is not None and candidate < 0:
                raise InputError(f"policy.{name}: negative value is not allowed")
            kwargs[name] = getattr(cls(), name) if candidate is None else candidate
        for name in ("require_cgroup_evidence", "fail_on_oom_kill", "require_pids_limit"):
            candidate = raw.get(name)
            if candidate is not None and not isinstance(candidate, bool):
                raise InputError(f"policy.{name}: expected a boolean")
            kwargs[name] = getattr(cls(), name) if candidate is None else candidate
        return cls(**kwargs)

    def as_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["cpu_tolerance_percent"] = str(self.cpu_tolerance_percent)
        data["throttle_ratio_threshold"] = str(self.throttle_ratio_threshold)
        data["memory_throttling_factor"] = (
            None if self.memory_throttling_factor is None else str(self.memory_throttling_factor)
        )
        return data


@dataclass(frozen=True, slots=True)
class Declared:
    cpu_millis: int | None = None
    memory_bytes: int | None = None
    cpu_request_millis: int | None = None
    memory_request_bytes: int | None = None
    pids_limit: int | None = None
    qos: str | None = None
    status_cpu_millis: int | None = None
    status_memory_bytes: int | None = None
    source: str | None = None

    def __post_init__(self) -> None:
        if self.qos is None:
            object.__setattr__(
                self,
                "qos",
                _derive_qos(
                    self.cpu_millis,
                    self.memory_bytes,
                    self.cpu_request_millis,
                    self.memory_request_bytes,
                ),
            )

    @classmethod
    def from_dict(cls, value: Any) -> "Declared":
        raw = _mapping(value, "declared")
        allowed = frozenset(item.name for item in fields(cls))
        _keys(raw, allowed, "declared")
        numeric = frozenset(
            {
                "cpu_millis",
                "memory_bytes",
                "cpu_request_millis",
                "memory_request_bytes",
                "pids_limit",
                "status_cpu_millis",
                "status_memory_bytes",
            }
        )
        kwargs = {name: _optional_int(raw.get(name), f"declared.{name}") for name in numeric}
        kwargs["source"] = _optional_str(raw.get("source"), "declared.source")
        qos = _optional_str(raw.get("qos"), "declared.qos")
        kwargs["qos"] = qos
        if qos is not None and qos not in _QOS:
            raise InputError(f"declared.qos: expected one of {', '.join(sorted(_QOS))}")
        if qos is None:
            kwargs["qos"] = _derive_qos(
                kwargs["cpu_millis"],
                kwargs["memory_bytes"],
                kwargs["cpu_request_millis"],
                kwargs["memory_request_bytes"],
            )
        return cls(**kwargs)


def _derive_qos(
    cpu: int | None, memory: int | None, cpu_request: int | None, memory_request: int | None
) -> str:
    limits = (cpu, memory)
    requests = (cpu_request, memory_request)
    if all(item is None for item in limits + requests):
        return "BestEffort"
    if all(item is not None for item in limits + requests) and limits == requests:
        return "Guaranteed"
    return "Burstable"


@dataclass(frozen=True, slots=True)
class Configured:
    cpu_millis: int | None = None
    memory_bytes: int | None = None
    memory_reservation_bytes: int | None = None
    pids_limit: int | None = None
    cpu_quota: int | None = None
    cpu_period: int | None = None
    source: str | None = None

    @classmethod
    def from_dict(cls, value: Any) -> "Configured":
        raw = _mapping(value, "configured")
        allowed = frozenset(item.name for item in fields(cls))
        _keys(raw, allowed, "configured")
        kwargs = {name: _optional_int(raw.get(name), f"configured.{name}") for name in allowed if name != "source"}
        kwargs["source"] = _optional_str(raw.get("source"), "configured.source")
        return cls(**kwargs)


@dataclass(frozen=True, slots=True)
class Enforced:
    cpu_quota: int | None = None
    cpu_period: int | None = None
    memory_max: int | None = None
    memory_high: int | None = None
    memory_low: int | None = None
    pids_max: int | None = None
    nr_periods: int | None = None
    nr_throttled: int | None = None
    throttled_usec: int | None = None
    oom_kill: int | None = None
    max_events: int | None = None
    high_events: int | None = None
    source: str | None = None

    @classmethod
    def from_dict(cls, value: Any) -> "Enforced":
        raw = _mapping(value, "enforced")
        allowed = frozenset(item.name for item in fields(cls))
        _keys(raw, allowed, "enforced")
        kwargs = {name: _optional_int(raw.get(name), f"enforced.{name}") for name in allowed if name != "source"}
        kwargs["source"] = _optional_str(raw.get("source"), "enforced.source")
        return cls(**kwargs)


@dataclass(frozen=True, slots=True)
class Workload:
    id: str
    declared: Declared | None = None
    configured: Configured | None = None
    enforced: Enforced | None = None

    @classmethod
    def from_dict(cls, value: Any) -> "Workload":
        raw = _mapping(value, "workload")
        _keys(raw, frozenset({"id", "declared", "configured", "enforced"}), "workload")
        identifier = raw.get("id")
        if not isinstance(identifier, str) or not identifier.strip():
            raise InputError("workload.id: expected a non-empty string")
        return cls(
            id=identifier,
            declared=Declared.from_dict(raw["declared"]) if raw.get("declared") is not None else None,
            configured=Configured.from_dict(raw["configured"]) if raw.get("configured") is not None else None,
            enforced=Enforced.from_dict(raw["enforced"]) if raw.get("enforced") is not None else None,
        )

    def as_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "declared": asdict(self.declared) if self.declared is not None else None,
            "configured": asdict(self.configured) if self.configured is not None else None,
            "enforced": asdict(self.enforced) if self.enforced is not None else None,
        }


def merge_workloads(left: Workload, right: Workload) -> Workload:
    """Merge partial evidence for one workload without ever replacing a known value with None."""
    if left.id != right.id:
        raise InputError(f"cannot merge workloads with different ids: {left.id!r} and {right.id!r}")
    return Workload(
        id=left.id,
        declared=_merge_dataclass(left.declared, right.declared, Declared),
        configured=_merge_dataclass(left.configured, right.configured, Configured),
        enforced=_merge_dataclass(left.enforced, right.enforced, Enforced),
    )


def _merge_dataclass(left: Any, right: Any, kind: type) -> Any:
    if left is None:
        return right
    if right is None:
        return left
    values: dict[str, Any] = {}
    for field in fields(kind):
        name = field.name
        first = getattr(left, name)
        second = getattr(right, name)
        if first is not None and second is not None and first != second:
            raise InputError(f"conflicting evidence for {kind.__name__}.{name}: {first!r} vs {second!r}")
        values[name] = first if first is not None else second
    return kind(**values)


@dataclass(frozen=True, slots=True)
class Bundle:
    policy: Policy
    workloads: tuple[Workload, ...]

    @classmethod
    def from_dict(cls, value: Any) -> "Bundle":
        raw = _mapping(value, "bundle")
        _keys(raw, frozenset({"schema", "attribution", "policy", "workloads"}), "bundle")
        schema = raw.get("schema")
        if schema not in _SCHEMA_NAMES:
            raise InputError(f"schema: expected one of {', '.join(sorted(_SCHEMA_NAMES))}")
        attribution = raw.get("attribution")
        if attribution is not None and attribution != ATTRIBUTION:
            raise InputError(f"attribution: expected {ATTRIBUTION!r}")
        items = raw.get("workloads")
        if not isinstance(items, list) or not items:
            raise InputError("workloads: expected a non-empty array")
        workloads = tuple(Workload.from_dict(item) for item in items)
        identifiers = [item.id for item in workloads]
        if len(identifiers) != len(set(identifiers)):
            raise InputError("workloads: duplicate workload id")
        policy = Policy.from_dict(raw.get("policy", {}))
        return cls(policy=policy, workloads=workloads)

    def as_dict(self) -> dict[str, Any]:
        return {
            "schema": "baysöz-limitproof/v1",
            "attribution": ATTRIBUTION,
            "policy": self.policy.as_dict(),
            "workloads": [item.as_dict() for item in self.workloads],
        }


@dataclass(frozen=True, slots=True)
class Finding:
    rule_id: str
    severity: str
    workload_id: str
    message: str
    expected: str
    actual: str
    source: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


__all__ = [
    "ATTRIBUTION",
    "Bundle",
    "Configured",
    "Declared",
    "Enforced",
    "Finding",
    "Policy",
    "Workload",
    "merge_workloads",
]
