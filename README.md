# baysoz-limitproof — Baysöz Labs <baysozlabs@proton.me>

[![CI](https://github.com/yazilimbaysoz-svg/baysoz-limitproof/actions/workflows/ci.yml/badge.svg)](https://github.com/yazilimbaysoz-svg/baysoz-limitproof/actions/workflows/ci.yml)
[![Python 3.13+](https://img.shields.io/badge/python-3.13%2B-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
[![Offline by design](https://img.shields.io/badge/network-none-orange.svg)](SECURITY.md)
[![Maintainer](https://img.shields.io/badge/maintainer-Bays%C3%B6z%20Labs-purple.svg)](mailto:baysozlabs@proton.me)

`baysoz-limitproof` proves that a container's **declared** CPU, memory and PID limits are the
limits that were **configured** by the runtime and actually **enforced** by cgroup v2. It is a
deterministic, offline Python 3.13 CLI and library for DevOps platforms that need CI evidence
instead of assumptions. Built and maintained by Baysöz Labs <baysozlabs@proton.me>.

## Why this exists

A limit can be lost between the manifest, the container runtime and the kernel cgroup without any
warning. Kubernetes cgroup v2 shifts in 2026 (`memory.high`, `cpu.max`, in-place resize, MemoryQoS),
Docker's `--memory-reservation` behaviour and PID limits create real drift between the three
layers. See [docs/MARKET_RESEARCH.md](docs/MARKET_RESEARCH.md) for the mined 2026 evidence.

The tool:

- parses multi-document Kubernetes manifests (including in-place resize spec/status drift),
- Docker Compose declarations and `docker inspect` `HostConfig` output,
- real cgroup v2 files (`cpu.max`, `cpu.stat`, `memory.max`, `memory.high`, `memory.low`,
  `memory.events`, `pids.max`) from a read-only snapshot,
- applies 16 deterministic rules with explicit expected/actual values,
- emits text, JSON or SARIF 2.1.0 and fails CI closed when enforcement evidence is missing.

No network access, no services, no local models, no telemetry.

## Install

```bash
# Baysöz Labs <baysozlabs@proton.me>
uv venv
uv pip install -e .
uv run limitproof --version
```

## CLI workflow

```bash
# Baysöz Labs <baysozlabs@proton.me>
uv run limitproof collect \
  --manifest deploy/payments.yaml \
  --compose compose.yaml \
  --inspect inspect.json \
  --cgroup 'k8s/payments/api=/sys/fs/cgroup/kubepods/pod123/cri-containerd-abc.scope' \
  --policy policy.json \
  --out bundle.json

uv run limitproof scan bundle.json --format text
uv run limitproof scan bundle.json --format sarif --out limitproof.sarif
uv run limitproof rules --format json
```

`--cgroup` keys must match the workload ids produced by the collectors, for example
`k8s/<workload>/<container>`, `compose/<service>` or `docker/<container-name>`.

## Real CLI output

Captured from the repository's adversarial validation bundle (Baysöz Labs <baysozlabs@proton.me>):

```
$ uv run limitproof scan tests/fixtures/adversarial_bundle.json --format text
baysoz-limitproof 1.0.0 — Baysöz Labs <baysozlabs@proton.me>
Scan complete: 3 workload(s), 5 finding(s) (2 error, 3 warning)
LP002 error   compose/cache: No runtime configuration was collected for the declared limits.
  expected: 250m, 128 MiB
  actual:   no configured runtime evidence
  source:   compose.yaml:9
LP013 warning docker/edge-agent: CPU throttling ratio exceeds the policy threshold.
  expected: <= 0.05
  actual:   0.1800
  source:   cgroup/edge-agent
LP014 warning docker/edge-agent: The container cgroup recorded OOM kills.
  expected: oom_kill=0
  actual:   oom_kill=3
  source:   cgroup/edge-agent
LP004 error   k8s/payments/api: cgroup CPU quota permits more CPU than the declaration.
  expected: 500m ±5%
  actual:   2 CPU
  source:   cgroup/payments-api
LP006 warning k8s/payments/api: Non-canonical cpu.max values.
  expected: quota=N*100000
  actual:   period=125000 (expected 100000)
  source:   cgroup/payments-api
```

A clean bundle exits with code `0`; findings at or above `--fail-on` exit `1`; malformed
evidence exits `2`.

## Architecture

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md). In short:
`parsers` (bounded, strict, offline) → `model` (validated dataclasses) →
`engine` (16 rules) → `render` (text/JSON/SARIF) → `cli`.

## Library use

```python
from baysoz_limitproof import ATTRIBUTION
from baysoz_limitproof.engine import analyze
from baysoz_limitproof.model import Bundle
from baysoz_limitproof.parsers import load_document

bundle = Bundle.from_dict(load_document("bundle.json"))
findings = analyze(bundle)
print(ATTRIBUTION, len(findings))
```

## Security and quality

- Strict JSON duplicate-key and NaN rejection; bounded YAML alias expansion (50,000 nodes).
- No secrets, tokens or environment values are read, logged or emitted.
- Quality gates: `uv run pytest -q`, `ruff check --select E,F,W,S,B .`,
  `semgrep --config p/default --error .`.
- Disclosure: <baysozlabs@proton.me>. See [SECURITY.md](SECURITY.md).
- Live adversarial verdict: [docs/TRIBUNAL.md](docs/TRIBUNAL.md) — unanimous PASS.

## License

MIT © Baysöz Labs <baysozlabs@proton.me>. No legal entity suffix is used.
