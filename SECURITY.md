# SECURITY.md — Baysöz Labs <baysozlabs@proton.me>

## Scope

`baysoz-limitproof` is an offline, read-only analyzer. It never opens sockets, starts services,
loads local models, executes shell commands or reads environment variables. All inputs are local
files explicitly supplied by the operator.

## Threat model and mitigations

| Threat | Mitigation |
| --- | --- |
| Malicious YAML alias expansion ("billion laughs") | YAML aliases rejected outright; 50,000-node budget and 8 MiB file cap |
| Duplicate keys hiding a stricter limit | Duplicate mappings rejected in JSON and YAML |
| `NaN`/`Infinity` bypassing numeric checks | JSON constants rejected; `Decimal.is_finite()` enforced |
| Absurd exponents or negative quantities | Magnitude capped at 1e15; negatives rejected |
| Conflicting duplicate workload evidence | `merge_workloads` raises instead of choosing a value |
| Secret leakage | Only resource numbers and operator-supplied source paths are emitted; no environment or token access |
| Missing enforcement evidence | Default policy fails closed (`require_cgroup_evidence=true`) |
| Path surprises | Paths come from the operator; no globbing outside explicit arguments, no symlink-following writes |

Maintainer: Baysöz Labs <baysozlabs@proton.me>

## Safe usage

Run `collect` on a trusted snapshot directory and commit the normalized bundle, not the raw
`/sys/fs/cgroup` paths, when sharing evidence across teams. SARIF output contains source paths
from the supplied bundle; review them before uploading to a public code-scanning dashboard.

## Vulnerability disclosure

Report security issues privately to <baysozlabs@proton.me>. Include a minimal bundle, the command
executed and the observed impact. Do not open public issues with exploitable fixtures.

Baysöz Labs <baysozlabs@proton.me>
