"""Baysöz Labs <baysozlabs@proton.me> — validated model tests."""

from decimal import Decimal
import pytest

from baysoz_limitproof.errors import InputError
from baysoz_limitproof.model import Bundle, Declared, Policy, Workload, merge_workloads

from conftest import ATTRIBUTION


def test_bundle_requires_known_schema_and_attribution(clean_bundle: dict) -> None:
    bundle = Bundle.from_dict(clean_bundle)
    assert bundle.as_dict()["attribution"] == ATTRIBUTION
    clean_bundle["schema"] = "unknown/v9"
    with pytest.raises(InputError):
        Bundle.from_dict(clean_bundle)
    clean_bundle["schema"] = "baysöz-limitproof/v1"
    clean_bundle["attribution"] = "Somebody Else"
    with pytest.raises(InputError):
        Bundle.from_dict(clean_bundle)


def test_bundle_rejects_unknown_fields_and_duplicate_ids(clean_bundle: dict) -> None:
    clean_bundle["unexpected"] = 1
    with pytest.raises(InputError, match="unknown field"):
        Bundle.from_dict(clean_bundle)
    del clean_bundle["unexpected"]
    clean_bundle["workloads"].append(clean_bundle["workloads"][0])
    with pytest.raises(InputError, match="duplicate workload id"):
        Bundle.from_dict(clean_bundle)


@pytest.mark.parametrize(
    ("cpu", "memory", "cpu_request", "memory_request", "qos"),
    [
        (500, 268435456, 500, 268435456, "Guaranteed"),
        (500, 268435456, 250, 134217728, "Burstable"),
        (None, None, None, None, "BestEffort"),
    ],
)
def test_qos_derivation(cpu: int, memory: int, cpu_request: int, memory_request: int, qos: str) -> None:
    declared = Declared(
        cpu_millis=cpu,
        memory_bytes=memory,
        cpu_request_millis=cpu_request,
        memory_request_bytes=memory_request,
    )
    assert declared.qos == qos


def test_declared_rejects_bad_qos_and_negative_values() -> None:
    with pytest.raises(InputError):
        Declared.from_dict({"qos": "Mystery"})
    with pytest.raises(InputError):
        Declared.from_dict({"cpu_millis": -5})


def test_policy_strict_validation() -> None:
    assert Policy.from_dict({}).cpu_tolerance_percent == Decimal("5")
    with pytest.raises(InputError):
        Policy.from_dict({"cpu_tolerance_percent": -1})
    with pytest.raises(InputError):
        Policy.from_dict({"memory_throttling_factor": 1.5})
    with pytest.raises(InputError):
        Policy.from_dict({"require_cgroup_evidence": "yes"})
    with pytest.raises(InputError):
        Policy.from_dict({"mystery": 1})
    serialized = Policy.from_dict({"memory_throttling_factor": 0.9}).as_dict()
    assert serialized["memory_throttling_factor"] == "0.9"


def test_merge_workloads_is_conservative() -> None:
    left = Workload(id="a", declared=Declared(cpu_millis=500))
    right = Workload(id="a", declared=Declared(memory_bytes=1024))
    merged = merge_workloads(left, right)
    assert merged.declared.cpu_millis == 500
    assert merged.declared.memory_bytes == 1024
    with pytest.raises(InputError, match="conflicting evidence"):
        merge_workloads(left, Workload(id="a", declared=Declared(cpu_millis=900)))
    with pytest.raises(InputError):
        merge_workloads(left, Workload(id="b"))


def test_workload_id_required() -> None:
    with pytest.raises(InputError):
        Workload.from_dict({"id": "  "})
