"""Baysöz Labs <baysozlabs@proton.me> — live CLI contract tests."""

import json
from pathlib import Path
import pytest

from baysoz_limitproof import ATTRIBUTION, __version__
from baysoz_limitproof.cli import main

FIXTURES = Path(__file__).parent / "fixtures"
BUNDLE = FIXTURES / "adversarial_bundle.json"


def test_version_and_help_are_attributed(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exit_info:
        main(["--version"])
    assert exit_info.value.code == 0
    assert ATTRIBUTION in capsys.readouterr().out
    with pytest.raises(SystemExit) as help_exit:
        main(["--help"])
    assert help_exit.value.code == 0
    assert ATTRIBUTION in capsys.readouterr().out


def test_scan_text_output(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["scan", str(BUNDLE), "--format", "text"]) == 1
    output = capsys.readouterr().out
    assert ATTRIBUTION in output
    assert "LP002" in output
    assert "LP004" in output
    assert "LP013" in output
    assert "expected:" in output
    assert "actual:" in output


def test_scan_json_output(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["scan", str(BUNDLE), "--format", "json"]) == 1
    payload = json.loads(capsys.readouterr().out)
    assert payload["attribution"] == ATTRIBUTION
    assert payload["version"] == __version__
    assert payload["summary"]["findings"] == 5
    assert payload["summary"]["errors"] == 2
    assert payload["summary"]["warnings"] == 3


def test_scan_sarif_output(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["scan", str(BUNDLE), "--format", "sarif"]) == 1
    payload = json.loads(capsys.readouterr().out)
    run = payload["runs"][0]
    assert payload["version"] == "2.1.0"
    assert len(run["tool"]["driver"]["rules"]) == 16
    assert run["tool"]["driver"]["organization"] == ATTRIBUTION
    assert len(run["results"]) == 5
    assert all(item["properties"]["attribution"] == ATTRIBUTION for item in run["results"])
    assert any("locations" in item for item in run["results"])


def test_scan_out_and_fail_on_none(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    target = tmp_path / "report.sarif"
    assert main(["scan", str(BUNDLE), "--format", "sarif", "--out", str(target)]) == 1
    assert ATTRIBUTION in capsys.readouterr().out
    assert json.loads(target.read_text(encoding="utf-8"))["version"] == "2.1.0"
    assert main(["scan", str(BUNDLE), "--fail-on", "none"]) == 0
    assert "Scan complete" in capsys.readouterr().out


def test_scan_fail_on_warning(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    clean = tmp_path / "clean.json"
    clean.write_text(
        json.dumps(
            {
                "schema": "baysöz-limitproof/v1",
                "attribution": ATTRIBUTION,
                "workloads": [
                    {
                        "id": "clean/api",
                        "declared": {"cpu_millis": 500, "memory_bytes": 268435456},
                        "configured": {"cpu_millis": 500, "memory_bytes": 268435456},
                        "enforced": {
                            "cpu_quota": 50000,
                            "cpu_period": 100000,
                            "memory_max": 268435456,
                            "nr_periods": 1000,
                            "nr_throttled": 20,
                            "oom_kill": 0,
                        },
                    }
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    assert main(["scan", str(clean), "--fail-on", "warning"]) == 0
    capsys.readouterr()
    assert main(["scan", str(clean)]) == 0
    assert "PASS" in capsys.readouterr().out


def test_invalid_bundle_exits_two(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    broken = tmp_path / "broken.json"
    broken.write_text('{"schema": "wrong/v1"}', encoding="utf-8")
    assert main(["scan", str(broken)]) == 2
    captured = capsys.readouterr()
    assert "error:" in captured.err
    assert ATTRIBUTION in captured.err


def test_rules_command(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["rules", "--format", "json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["attribution"] == ATTRIBUTION
    assert len(payload["rules"]) == 16


def test_collect_then_scan(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    from test_parsers import make_cgroup

    cgroup = make_cgroup(tmp_path)
    policy = tmp_path / "policy.json"
    policy.write_text("{}", encoding="utf-8")
    bundle_path = tmp_path / "bundle.json"
    assert (
        main(
            [
                "collect",
                "--manifest",
                str(FIXTURES / "k8s.yaml"),
                "--compose",
                str(FIXTURES / "compose.yaml"),
                "--inspect",
                str(FIXTURES / "inspect.json"),
                "--cgroup",
                f"k8s/payments/api={cgroup}",
                "--policy",
                str(policy),
                "--out",
                str(bundle_path),
            ]
        )
        == 0
    )
    assert ATTRIBUTION in capsys.readouterr().out
    bundle = json.loads(bundle_path.read_text(encoding="utf-8"))
    assert bundle["attribution"] == ATTRIBUTION
    assert len(bundle["workloads"]) == 6
    assert main(["scan", str(bundle_path), "--fail-on", "none"]) == 0
    capsys.readouterr()
