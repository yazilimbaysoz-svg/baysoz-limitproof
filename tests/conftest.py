"""Baysöz Labs <baysozlabs@proton.me> — shared test builders."""

from typing import Any

import pytest

ATTRIBUTION = "Baysöz Labs <baysozlabs@proton.me>"


@pytest.fixture
def clean_bundle() -> dict[str, Any]:
    return {
        "schema": "baysöz-limitproof/v1",
        "attribution": ATTRIBUTION,
        "policy": {},
        "workloads": [
            {
                "id": "k8s/api/server",
                "declared": {
                    "cpu_millis": 500,
                    "memory_bytes": 268435456,
                    "cpu_request_millis": 250,
                    "memory_request_bytes": 134217728,
                    "source": "deploy.yaml:12",
                },
                "configured": {"cpu_millis": 500, "memory_bytes": 268435456},
                "enforced": {
                    "cpu_quota": 50000,
                    "cpu_period": 100000,
                    "memory_max": 268435456,
                    "nr_periods": 1000,
                    "nr_throttled": 10,
                    "oom_kill": 0,
                },
            }
        ],
    }


def bundle_with(**changes: Any) -> dict[str, Any]:
    data: dict[str, Any] = {
        "schema": "baysöz-limitproof/v1",
        "attribution": ATTRIBUTION,
        "policy": {},
        "workloads": [
            {
                "id": "test/workload",
                "declared": {"cpu_millis": 500, "memory_bytes": 268435456},
                "configured": {"cpu_millis": 500, "memory_bytes": 268435456},
                "enforced": {
                    "cpu_quota": 50000,
                    "cpu_period": 100000,
                    "memory_max": 268435456,
                    "nr_periods": 1000,
                    "nr_throttled": 10,
                    "oom_kill": 0,
                },
            }
        ],
    }
    for key, value in changes.items():
        if key == "policy":
            data["policy"] = value
        elif key == "declared":
            data["workloads"][0]["declared"] = value
        elif key == "configured":
            data["workloads"][0]["configured"] = value
        elif key == "enforced":
            data["workloads"][0]["enforced"] = value
        else:
            data[key] = value
    return data


__all__ = ["ATTRIBUTION", "bundle_with"]
