"""Baysöz Labs <baysozlabs@proton.me> — offline collector and adversarial input tests."""

from pathlib import Path
import pytest

from baysoz_limitproof.errors import InputError
from baysoz_limitproof.model import Bundle
from baysoz_limitproof.parsers import (
    collect_bundle,
    load_document,
    parse_cgroup_assignment,
    parse_compose,
    parse_inspect,
    parse_kubernetes,
    read_cgroup,
)

FIXTURES = Path(__file__).parent / "fixtures"


def make_cgroup(root: Path) -> Path:
    target = root / "cgroup"
    target.mkdir()
    (target / "cpu.max").write_text("200000 100000\n", encoding="utf-8")
    (target / "cpu.stat").write_text("usage_usec 12\nnr_periods 1000\nnr_throttled 180\n", encoding="utf-8")
    (target / "memory.max").write_text("268435456\n", encoding="utf-8")
    (target / "memory.high").write_text("max\n", encoding="utf-8")
    (target / "memory.events").write_text("low 0\nhigh 1\nmax 4\noom 3\noom_kill 3\n", encoding="utf-8")
    (target / "pids.max").write_text("512\n", encoding="utf-8")
    return target


def test_parse_kubernetes_multidocument_and_resize_status() -> None:
    workloads = parse_kubernetes(FIXTURES / "k8s.yaml")
    by_id = {item.id: item for item in workloads}
    assert set(by_id) == {"k8s/payments/api", "k8s/payments/migrate", "k8s/diag/shell"}
    api = by_id["k8s/payments/api"].declared
    assert api.cpu_millis == 500
    assert api.memory_bytes == 268435456
    assert api.cpu_request_millis == 250
    assert api.memory_request_bytes == 134217728
    assert api.status_cpu_millis == 250
    assert api.qos == "Burstable"
    assert api.source.endswith(".yaml:10")
    assert by_id["k8s/payments/migrate"].declared.cpu_millis == 250
    assert by_id["k8s/diag/shell"].declared.qos == "BestEffort"


def test_parse_compose_legacy_and_deploy_limits() -> None:
    by_id = {item.id: item.declared for item in parse_compose(FIXTURES / "compose.yaml")}
    assert by_id["compose/api"].cpu_millis == 500
    assert by_id["compose/api"].memory_bytes == 512000000
    assert by_id["compose/api"].pids_limit == 256
    assert by_id["compose/cache"].cpu_millis == 250
    assert by_id["compose/cache"].memory_bytes is None


def test_parse_inspect_hostconfig() -> None:
    workloads = parse_inspect(FIXTURES / "inspect.json")
    assert len(workloads) == 1
    configured = workloads[0].configured
    assert configured.cpu_millis == 500
    assert configured.memory_bytes == 268435456
    assert configured.memory_reservation_bytes == 536870912
    assert configured.pids_limit == 256


def test_read_cgroup_snapshot(tmp_path: Path) -> None:
    enforced = read_cgroup(make_cgroup(tmp_path))
    assert enforced.cpu_quota == 200000
    assert enforced.cpu_period == 100000
    assert enforced.memory_max == 268435456
    assert enforced.memory_high is None
    assert enforced.pids_max == 512
    assert enforced.nr_periods == 1000
    assert enforced.nr_throttled == 180
    assert enforced.oom_kill == 3


def test_read_cgroup_rejects_malformed_cpu_max(tmp_path: Path) -> None:
    target = make_cgroup(tmp_path)
    (target / "cpu.max").write_text("garbage\n", encoding="utf-8")
    with pytest.raises(InputError, match="cpu.max"):
        read_cgroup(target)


def test_collect_bundle_merges_layers(tmp_path: Path) -> None:
    cgroup = make_cgroup(tmp_path)
    bundle = collect_bundle(
        [str(FIXTURES / "k8s.yaml")],
        [str(FIXTURES / "compose.yaml")],
        [str(FIXTURES / "inspect.json")],
        [f"k8s/payments/api={cgroup}"],
        {},
    )
    by_id = {item.id: item for item in bundle.workloads}
    assert set(by_id) == {
        "k8s/payments/api",
        "k8s/payments/migrate",
        "k8s/diag/shell",
        "compose/api",
        "compose/cache",
        "docker/edge-agent",
    }
    assert by_id["k8s/payments/api"].enforced.cpu_quota == 200000
    assert by_id["compose/api"].declared.memory_bytes == 512000000
    assert Bundle.from_dict(bundle.as_dict()).workloads == bundle.workloads


def test_collect_bundle_rejects_conflicting_duplicate_evidence(tmp_path: Path) -> None:
    conflicting = tmp_path / "conflicting.yaml"
    conflicting.write_text(
        "kind: Pod\n"
        "metadata:\n"
        "  name: payments\n"
        "spec:\n"
        "  containers:\n"
        "    - name: api\n"
        "      resources:\n"
        "        limits:\n"
        "          cpu: 900m\n",
        encoding="utf-8",
    )
    with pytest.raises(InputError, match="conflicting evidence"):
        collect_bundle(
            [str(FIXTURES / "k8s.yaml"), str(conflicting)],
            [],
            [],
            [],
            {},
        )


def test_collect_bundle_requires_a_source() -> None:
    with pytest.raises(InputError, match="no workloads"):
        collect_bundle([], [], [], [], {})


def test_parse_cgroup_assignment_validation() -> None:
    assert parse_cgroup_assignment("k8s/api/server=/sys/fs/cgroup/x") == (
        "k8s/api/server",
        "/sys/fs/cgroup/x",
    )
    with pytest.raises(InputError):
        parse_cgroup_assignment("missing-equals")


def test_json_strictness(tmp_path: Path) -> None:
    duplicate = tmp_path / "duplicate.json"
    duplicate.write_text('{"a": 1, "a": 2}', encoding="utf-8")
    with pytest.raises(InputError, match="duplicate JSON key"):
        load_document(duplicate)
    nan = tmp_path / "nan.json"
    nan.write_text('{"value": NaN}', encoding="utf-8")
    with pytest.raises(InputError, match="JSON constant"):
        load_document(nan)


def test_yaml_alias_expansion_is_bounded(tmp_path: Path) -> None:
    lines = ["a0: &a0 [1, 1]"]
    for index in range(1, 26):
        lines.append(f"a{index}: &a{index} [*a{index - 1}, *a{index - 1}]")
    hostile = tmp_path / "alias.yaml"
    hostile.write_text("\n".join(lines) + "\n", encoding="utf-8")
    with pytest.raises(InputError, match="aliases are not accepted"):
        load_document(hostile)


def test_yaml_duplicate_key_is_rejected(tmp_path: Path) -> None:
    hostile = tmp_path / "duplicate.yaml"
    hostile.write_text("cpu: 500m\ncpu: 250m\n", encoding="utf-8")
    with pytest.raises(InputError, match="duplicate YAML mapping key"):
        load_document(hostile)
