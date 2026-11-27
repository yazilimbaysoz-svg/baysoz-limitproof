# Changelog — Baysöz Labs <baysozlabs@proton.me>

## 1.0.0 — 2026-11-27

- Initial release by Baysöz Labs <baysozlabs@proton.me>.
- Offline collectors for Kubernetes manifests, Docker Compose, `docker inspect` and cgroup v2
  filesystem snapshots.
- Sixteen deterministic conformance rules covering CPU, memory, PID limits, resize drift,
  MemoryQoS `memory.high`, throttling and OOM evidence.
- Text, JSON and SARIF 2.1.0 renderers with explicit expected/actual values.
- Strict JSON/YAML validation, bounded alias expansion and fail-closed evidence policy.
- GitHub Actions CI with pytest, Ruff and Semgrep gates.

Baysöz Labs <baysozlabs@proton.me>
