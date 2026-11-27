"""Baysöz Labs <baysozlabs@proton.me> — all sixteen conformance rules under adversarial input."""

from decimal import Decimal, ROUND_HALF_UP

from baysoz_limitproof.engine import RULES, analyze
from baysoz_limitproof.model import Bundle

from conftest import bundle_with


def rules_for(data: dict) -> set[str]:
    return {item.rule_id for item in analyze(Bundle.from_dict(data))}


def test_all_rules_are_documented() -> None:
    assert len(RULES) == 16
    assert set(RULES) == {f"LP{number:03d}" for number in range(1, 17)}
    for metadata in RULES.values():
        assert metadata["severity"] in {"error", "warning"}
        assert metadata["remediation"]


def test_clean_bundle_has_no_findings(clean_bundle: dict) -> None:
    assert analyze(Bundle.from_dict(clean_bundle)) == ()


def test_lp001_missing_declaration() -> None:
    data = bundle_with(declared={"cpu_millis": 500})
    assert "LP001" in rules_for(data)


def test_lp002_missing_runtime_configuration() -> None:
    assert "LP002" in rules_for(bundle_with(configured={}))


def test_lp003_missing_enforcement_fail_closed() -> None:
    assert "LP003" in rules_for(bundle_with(enforced=None))
    policy = {"require_cgroup_evidence": False}
    assert "LP003" not in rules_for(bundle_with(policy=policy, enforced=None))


def test_lp004_cpu_quota_wider() -> None:
    data = bundle_with(enforced={"cpu_quota": 200000, "cpu_period": 100000, "memory_max": 268435456})
    assert "LP004" in rules_for(data)


def test_lp005_cpu_quota_narrower() -> None:
    data = bundle_with(enforced={"cpu_quota": 40000, "cpu_period": 100000, "memory_max": 268435456})
    assert "LP005" in rules_for(data)


def test_lp006_noncanonical_period() -> None:
    data = bundle_with(enforced={"cpu_quota": 62500, "cpu_period": 125000, "memory_max": 268435456})
    assert "LP006" in rules_for(data)


def test_lp007_memory_max_wider_and_unlimited() -> None:
    wider = bundle_with(enforced={"cpu_quota": 50000, "cpu_period": 100000, "memory_max": 536870912})
    unlimited = bundle_with(enforced={"cpu_quota": 50000, "cpu_period": 100000})
    assert "LP007" in rules_for(wider)
    assert "LP007" in rules_for(unlimited)


def test_lp008_memory_max_narrower() -> None:
    data = bundle_with(enforced={"cpu_quota": 50000, "cpu_period": 100000, "memory_max": 134217728})
    assert "LP008" in rules_for(data)


def test_lp009_memory_high_ordering() -> None:
    equal = bundle_with(
        enforced={"cpu_quota": 50000, "cpu_period": 100000, "memory_max": 268435456, "memory_high": 268435456}
    )
    above = bundle_with(
        enforced={"cpu_quota": 50000, "cpu_period": 100000, "memory_max": 268435456, "memory_high": 300000000}
    )
    assert "LP009" in rules_for(equal)
    assert "LP009" in rules_for(above)


def test_lp010_memoryqos_expected_high() -> None:
    declared = {
        "cpu_millis": 500,
        "memory_bytes": 268435456,
        "cpu_request_millis": 250,
        "memory_request_bytes": 134217728,
    }
    expected = int(
        (Decimal(134217728) + (Decimal(268435456) - Decimal(134217728)) * Decimal("0.9")).to_integral_value(
            rounding=ROUND_HALF_UP
        )
    )
    policy = {"memory_throttling_factor": 0.9}
    missing = bundle_with(policy=policy, declared=declared)
    wrong = bundle_with(
        policy=policy,
        declared=declared,
        enforced={
            "cpu_quota": 50000,
            "cpu_period": 100000,
            "memory_max": 268435456,
            "memory_high": 134217728,
        },
    )
    correct = bundle_with(
        policy=policy,
        declared=declared,
        enforced={
            "cpu_quota": 50000,
            "cpu_period": 100000,
            "memory_max": 268435456,
            "memory_high": expected,
        },
    )
    assert "LP010" in rules_for(missing)
    assert "LP010" in rules_for(wrong)
    assert "LP010" not in rules_for(correct)


def test_lp011_pid_limit_missing_or_wide() -> None:
    policy = {"require_pids_limit": True}
    data = bundle_with(policy=policy, declared={"cpu_millis": 500, "memory_bytes": 268435456, "pids_limit": 256})
    assert "LP011" in rules_for(data)
    enforced = {
        "cpu_quota": 50000,
        "cpu_period": 100000,
        "memory_max": 268435456,
        "pids_max": 512,
    }
    assert "LP011" in rules_for(bundle_with(declared=data["workloads"][0]["declared"], enforced=enforced))
    assert "LP011" in rules_for(bundle_with(policy=policy))


def test_lp012_inplace_resize_drift() -> None:
    declared = {
        "cpu_millis": 500,
        "memory_bytes": 268435456,
        "status_cpu_millis": 250,
        "status_memory_bytes": 134217728,
    }
    assert "LP012" in rules_for(bundle_with(declared=declared))


def test_lp013_cpu_throttling() -> None:
    enforced = {
        "cpu_quota": 50000,
        "cpu_period": 100000,
        "memory_max": 268435456,
        "nr_periods": 1000,
        "nr_throttled": 200,
    }
    assert "LP013" in rules_for(bundle_with(enforced=enforced))


def test_lp014_oom_kills() -> None:
    enforced = {"cpu_quota": 50000, "cpu_period": 100000, "memory_max": 268435456, "oom_kill": 3}
    assert "LP014" in rules_for(bundle_with(enforced=enforced))
    policy = {"fail_on_oom_kill": False}
    assert "LP014" not in rules_for(bundle_with(policy=policy, enforced=enforced))


def test_lp015_runtime_drift() -> None:
    assert "LP015" in rules_for(bundle_with(configured={"cpu_millis": 1000, "memory_bytes": 268435456}))


def test_lp016_soft_limit_ordering() -> None:
    configured = {
        "cpu_millis": 500,
        "memory_bytes": 268435456,
        "memory_reservation_bytes": 268435456,
    }
    assert "LP016" in rules_for(bundle_with(configured=configured))
    enforced = {
        "cpu_quota": 50000,
        "cpu_period": 100000,
        "memory_max": 268435456,
        "memory_high": 200000000,
        "memory_low": 220000000,
    }
    assert "LP016" in rules_for(bundle_with(enforced=enforced))


def test_findings_are_stably_sorted_and_carry_expected_actual() -> None:
    data = bundle_with(configured={"cpu_millis": 1000, "memory_bytes": 536870912})
    first = analyze(Bundle.from_dict(data))
    second = analyze(Bundle.from_dict(data))
    assert first == second
    assert [(item.workload_id, item.rule_id) for item in first] == sorted(
        (item.workload_id, item.rule_id) for item in first
    )
    assert all(item.expected and item.actual for item in first)
