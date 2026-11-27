"""Baysöz Labs <baysozlabs@proton.me> — deterministic conformance rule engine."""

from decimal import Decimal, ROUND_HALF_UP
from .model import Bundle, Finding, Workload
from .units import format_bytes, format_count, format_millis

RULES: dict[str, dict[str, str]] = {
    "LP001": {
        "title": "Declared resource limits missing",
        "severity": "error",
        "remediation": "Set explicit CPU and memory limits on the workload before deployment.",
    },
    "LP002": {
        "title": "Configured runtime limits missing",
        "severity": "error",
        "remediation": "Verify the container runtime received the declared limits.",
    },
    "LP003": {
        "title": "Enforced cgroup evidence missing",
        "severity": "error",
        "remediation": "Collect cpu.max, memory.max and pids.max from the container cgroup.",
    },
    "LP004": {
        "title": "Enforced CPU quota wider than declared",
        "severity": "error",
        "remediation": "Inspect runtime flags, cgroup delegation and in-place resize state.",
    },
    "LP005": {
        "title": "Enforced CPU quota narrower than declared",
        "severity": "error",
        "remediation": "Align the cgroup quota with the declared CPU limit.",
    },
    "LP006": {
        "title": "Non-canonical cpu.max quota or period",
        "severity": "warning",
        "remediation": "Use a 100000 microsecond period and an integral quota.",
    },
    "LP007": {
        "title": "Enforced memory.max wider than declared",
        "severity": "error",
        "remediation": "Fix the runtime memory flag or the cgroup value before release.",
    },
    "LP008": {
        "title": "Enforced memory.max narrower than declared",
        "severity": "error",
        "remediation": "Align memory.max with the declared memory limit.",
    },
    "LP009": {
        "title": "memory.high invalid or above memory.max",
        "severity": "error",
        "remediation": "Keep memory.high strictly below memory.max and above the working set.",
    },
    "LP010": {
        "title": "Expected kubelet memory.high missing or wrong",
        "severity": "error",
        "remediation": "Supply the effective memoryThrottlingFactor in policy and check kubelet MemoryQoS.",
    },
    "LP011": {
        "title": "pids.max absent or wider than the declared PID limit",
        "severity": "error",
        "remediation": "Set pids_limit in Compose or enforce the PID limit at the runtime.",
    },
    "LP012": {
        "title": "In-place resize spec/status drift",
        "severity": "error",
        "remediation": "Wait for kubelet to enact the resize or roll back the specification.",
    },
    "LP013": {
        "title": "CPU throttling above policy threshold",
        "severity": "warning",
        "remediation": "Evaluate nr_throttled/nr_periods and resize the CPU limit from evidence.",
    },
    "LP014": {
        "title": "OOM kills observed in cgroup history",
        "severity": "warning",
        "remediation": "Investigate memory.events.oom_kill and the workload working set.",
    },
    "LP015": {
        "title": "Configured runtime limits drift from declaration",
        "severity": "error",
        "remediation": "Correct the container creation flags or the manifest.",
    },
    "LP016": {
        "title": "Soft memory limit ordering invalid",
        "severity": "error",
        "remediation": "Keep memory reservation and memory.low strictly below the hard limit.",
    },
}


def _within(value: int, target: int, tolerance: Decimal) -> bool:
    return abs(Decimal(value) - Decimal(target)) <= tolerance


def analyze(bundle: Bundle) -> tuple[Finding, ...]:
    """Evaluate every rule against normalized evidence; output is stable and side-effect free."""
    findings: list[Finding] = []
    policy = bundle.policy
    cpu_tolerance = Decimal(bundle.policy.cpu_tolerance_percent) / Decimal(100)

    def add(rule: str, workload: Workload, expected: str, actual: str, message: str) -> None:
        source = None
        for layer in (workload.declared, workload.configured, workload.enforced):
            if layer is not None and layer.source is not None:
                source = layer.source
        findings.append(
            Finding(
                rule_id=rule,
                severity=RULES[rule]["severity"],
                workload_id=workload.id,
                message=message,
                expected=expected,
                actual=actual,
                source=source,
            )
        )

    for workload in bundle.workloads:
        declared = workload.declared
        configured = workload.configured
        enforced = workload.enforced
        declared_cpu = None if declared is None else declared.cpu_millis
        declared_memory = None if declared is None else declared.memory_bytes
        declared_pids = None if declared is None else declared.pids_limit
        configured_cpu = None if configured is None else configured.cpu_millis
        configured_memory = None if configured is None else configured.memory_bytes
        configured_pids = None if configured is None else configured.pids_limit
        expected_cpu = declared_cpu if declared_cpu is not None else configured_cpu
        expected_memory = declared_memory if declared_memory is not None else configured_memory
        expected_pids = declared_pids if declared_pids is not None else configured_pids

        if declared_cpu is None or declared_memory is None:
            add(
                "LP001",
                workload,
                format_millis(declared_cpu) if declared_cpu is not None else "explicit CPU limit",
                format_millis(declared_cpu) if declared_cpu is None else format_bytes(declared_memory),
                "Declared CPU or memory limit is absent; the workload can become unbounded.",
            )
        missing_runtime: list[str] = []
        if expected_cpu is not None and configured_cpu is None:
            missing_runtime.append(format_millis(expected_cpu))
        if expected_memory is not None and configured_memory is None:
            missing_runtime.append(format_bytes(expected_memory))
        if missing_runtime:
            add(
                "LP002",
                workload,
                ", ".join(missing_runtime),
                "no configured runtime evidence",
                "No runtime configuration was collected for the declared limits.",
            )
        if policy.require_cgroup_evidence and enforced is None:
            add(
                "LP003",
                workload,
                "cgroup v2 evidence bundle",
                "missing",
                "Enforcement cannot be proven without cgroup files; failing closed.",
            )
            continue

        if enforced is not None:
            enforced_cpu = None
            if enforced.cpu_quota is not None and enforced.cpu_period:
                enforced_cpu = int(
                    (Decimal(enforced.cpu_quota) * 1000 / Decimal(enforced.cpu_period)).to_integral_value(
                        rounding=ROUND_HALF_UP
                    )
                )
            if expected_cpu is not None and enforced_cpu is not None:
                tolerance = Decimal(expected_cpu) * cpu_tolerance
                if enforced_cpu > expected_cpu + tolerance:
                    add(
                        "LP004",
                        workload,
                        f"{format_millis(expected_cpu)} ±{policy.cpu_tolerance_percent}%",
                        format_millis(enforced_cpu),
                        "cgroup CPU quota permits more CPU than the declaration.",
                    )
                elif enforced_cpu < expected_cpu - tolerance:
                    add(
                        "LP005",
                        workload,
                        f"{format_millis(expected_cpu)} ±{policy.cpu_tolerance_percent}%",
                        format_millis(enforced_cpu),
                        "cgroup CPU quota permits less CPU than the declaration.",
                    )
            if enforced.cpu_quota is None:
                add(
                    "LP004",
                    workload,
                    format_millis(expected_cpu) if expected_cpu is not None else "a finite CPU limit",
                    "cpu.max=max",
                    "CPU is unlimited in the cgroup while a limit is expected.",
                )
            canonical: list[str] = []
            if enforced.cpu_period != 100000:
                canonical.append(f"period={format_count(enforced.cpu_period)} (expected 100000)")
            if (
                enforced.cpu_quota is not None
                and enforced.cpu_period
                and enforced.cpu_quota > enforced.cpu_period
                and enforced.cpu_quota % enforced.cpu_period
            ):
                canonical.append(f"quota={enforced.cpu_quota} is not an integral period")
            if canonical:
                add("LP006", workload, "quota=N*100000", "; ".join(canonical), "Non-canonical cpu.max values.")

            if expected_memory is not None and enforced.memory_max is None:
                add(
                    "LP007",
                    workload,
                    format_bytes(expected_memory),
                    "memory.max=max",
                    "Memory is unlimited in the cgroup while a limit is expected.",
                )
            if enforced.memory_max is not None and expected_memory is not None:
                limit = Decimal(expected_memory) + Decimal(policy.memory_tolerance_bytes)
                lower = Decimal(expected_memory) - Decimal(policy.memory_tolerance_bytes)
                if Decimal(enforced.memory_max) > limit:
                    add(
                        "LP007",
                        workload,
                        format_bytes(expected_memory),
                        format_bytes(enforced.memory_max),
                        "memory.max is wider than the declared memory limit.",
                    )
                elif Decimal(enforced.memory_max) < lower:
                    add(
                        "LP008",
                        workload,
                        format_bytes(expected_memory),
                        format_bytes(enforced.memory_max),
                        "memory.max is narrower than the declared memory limit.",
                    )
            high = enforced.memory_high
            if high is not None:
                if enforced.memory_max is not None and high >= enforced.memory_max:
                    add(
                        "LP009",
                        workload,
                        f"memory.high < {format_bytes(enforced.memory_max)}",
                        format_bytes(high),
                        "memory.high must be strictly below memory.max to avoid immediate reclaim.",
                    )
                elif expected_memory is not None and high > expected_memory + policy.memory_tolerance_bytes:
                    add(
                        "LP009",
                        workload,
                        f"<= {format_bytes(expected_memory)}",
                        format_bytes(high),
                        "memory.high exceeds the declared memory limit.",
                    )
            if (
                declared is not None
                and declared.qos == "Burstable"
                and policy.memory_throttling_factor is not None
                and declared.memory_request_bytes is not None
                and declared.memory_bytes is not None
                and declared.memory_request_bytes < declared.memory_bytes
            ):
                factor = policy.memory_throttling_factor
                request = Decimal(declared.memory_request_bytes)
                limit = Decimal(declared.memory_bytes)
                expected_high = int((request + (limit - request) * factor).to_integral_value(ROUND_HALF_UP))
                if high is None or abs(Decimal(high) - Decimal(expected_high)) > policy.memory_tolerance_bytes:
                    add(
                        "LP010",
                        workload,
                        format_bytes(expected_high),
                        format_bytes(high),
                        "kubelet memory.high does not match the configured throttling factor.",
                    )
            if policy.require_pids_limit and expected_pids is None:
                add(
                    "LP011",
                    workload,
                    "a declared PID limit",
                    "none",
                    "Policy requires a PID limit, but none was declared or configured.",
                )
            if expected_pids is not None:
                if enforced.pids_max is None:
                    add(
                        "LP011",
                        workload,
                        format_count(expected_pids),
                        "pids.max=max",
                        "pids.max is unlimited while a PID limit is declared.",
                    )
                elif enforced.pids_max > expected_pids:
                    add(
                        "LP011",
                        workload,
                        format_count(expected_pids),
                        format_count(enforced.pids_max),
                        "pids.max is wider than the declared PID limit.",
                    )
            if enforced.memory_low is not None and high is not None and enforced.memory_low >= high:
                add(
                    "LP016",
                    workload,
                    f"memory.low < {format_bytes(high)}",
                    format_bytes(enforced.memory_low),
                    "memory.low must be below memory.high.",
                )
            if (
                enforced.nr_periods is not None
                and enforced.nr_throttled is not None
                and enforced.nr_periods >= policy.min_throttle_periods
                and enforced.nr_periods > 0
            ):
                ratio = Decimal(enforced.nr_throttled) / Decimal(enforced.nr_periods)
                if ratio > policy.throttle_ratio_threshold:
                    add(
                        "LP013",
                        workload,
                        f"<= {policy.throttle_ratio_threshold}",
                        f"{ratio:.4f}",
                        "CPU throttling ratio exceeds the policy threshold.",
                    )
            if policy.fail_on_oom_kill and enforced.oom_kill is not None and enforced.oom_kill > 0:
                add(
                    "LP014",
                    workload,
                    "oom_kill=0",
                    f"oom_kill={enforced.oom_kill}",
                    "The container cgroup recorded OOM kills.",
                )

        if declared is not None:
            if declared.status_cpu_millis is not None and declared.status_cpu_millis != declared_cpu:
                add(
                    "LP012",
                    workload,
                    format_millis(declared_cpu),
                    format_millis(declared.status_cpu_millis),
                    "Spec and status CPU limits disagree after an in-place resize.",
                )
            if declared.status_memory_bytes is not None and declared.status_memory_bytes != declared_memory:
                add(
                    "LP012",
                    workload,
                    format_bytes(declared_memory),
                    format_bytes(declared.status_memory_bytes),
                    "Spec and status memory limits disagree after an in-place resize.",
                )
        if configured is not None:
            if configured_cpu is not None and declared_cpu is not None and not _within(
                configured_cpu, declared_cpu, Decimal(declared_cpu) * cpu_tolerance
            ):
                add(
                    "LP015",
                    workload,
                    format_millis(declared_cpu),
                    format_millis(configured_cpu),
                    "Runtime CPU configuration drifted from the declaration.",
                )
            if configured_memory is not None and declared_memory is not None and not _within(
                configured_memory, declared_memory, Decimal(policy.memory_tolerance_bytes)
            ):
                add(
                    "LP015",
                    workload,
                    format_bytes(declared_memory),
                    format_bytes(configured_memory),
                    "Runtime memory configuration drifted from the declaration.",
                )
            if configured.memory_reservation_bytes is not None and configured.memory_bytes is not None:
                if configured.memory_reservation_bytes >= configured.memory_bytes:
                    add(
                        "LP016",
                        workload,
                        f"reservation < {format_bytes(configured.memory_bytes)}",
                        format_bytes(configured.memory_reservation_bytes),
                        "Memory reservation must be strictly below the hard memory limit.",
                    )

    return tuple(sorted(findings, key=lambda item: (item.workload_id, item.rule_id, item.message)))


__all__ = ["RULES", "analyze"]
