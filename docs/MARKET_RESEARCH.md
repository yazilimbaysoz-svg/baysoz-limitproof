# Market research — Baysöz Labs <baysozlabs@proton.me>

## Method and live evidence (November 2026)

Research was performed against the local inventory
`/home/runner/work/_temp/existing-repos.json` (45 repositories) and live GitHub search:

| Command | Representative result |
| --- | --- |
| `gh search repos --topic kubernetes --stars '>10000' --sort stars` | `kubernetes/kubernetes` 129,382 stars; `netdata/netdata` 81,656; `traefik/traefik` 65,735; `etcd-io/etcd` 52,658 |
| `gh search repos --topic devops --language python --stars '>1000' --sort stars` | `Tracer-Cloud/opensre` 15,841; `healthchecks/healthchecks` 10,557; `bridgecrewio/checkov` 9,179 |
| `gh search issues "cgroup v2" --repo kubernetes/kubernetes` | open issues [#144131](https://github.com/kubernetes/kubernetes/issues/144131), [#143026](https://github.com/kubernetes/kubernetes/issues/143026), [#141609](https://github.com/kubernetes/kubernetes/issues/141609), [#131567](https://github.com/kubernetes/kubernetes/issues/131567), [#144404](https://github.com/kubernetes/kubernetes/issues/144404) |
| `gh search issues "memory.max" --repo moby/moby` | [moby/moby#49599](https://github.com/moby/moby/issues/49599) — `--memory-reservation` fails to update `memory.high` on cgroup v2 |
| `gh search issues "resource limits not applied"` | [#1188](https://github.com/moltis-org/moltis/issues/1188), [#71](https://github.com/lollonet/snapMULTI/issues/71), [#1664](https://github.com/teststuffstash/homelab/issues/1664) |
| `gh search issues "pids.max"` | [#624](https://github.com/rappdw/sandy/issues/624), [#40327](https://github.com/stablyai/orca/issues/40327) |

Additional corroboration from live pages: [hermes-agent#116162](https://github.com/NousResearch/hermes-agent/issues/116162)
shows a transient Docker capability probe latching to "no limits" and silently leaving sandboxes
unbounded; the Kubernetes 2026 cgroup v2 shift write-up
(<https://kubernetes.io/blog/2026/10/06/kubernetes-cgroups-v2-shift>) documents in-place resize
spec/status divergence and `memory.high` calculation; the public audit lesson
(<https://runbook.academy/courses/docker/lessons/docker-auditing-resource-limits>) states the
core problem directly: limits can be lost between declaration, configuration and enforcement,
and nothing reports it.

## Ecosystem gap

The high-star ecosystem is mature at each individual layer: Kubernetes (129k) and containerd/runc
manage cgroups; Docker (moby) exposes runtime flags; Compose declares limits; Checkov (9k) audits
infrastructure declarations; Netdata (81k) observes counters. What is missing is a **deterministic,
offline, CI-grade proof** that a specific workload's declared limit survived all three layers.
The mined issues are not hypothetical: they describe silently absent limits, `memory.high` not
being written, `memory.max` changes triggering reclaim/OOM, cpuset disappearance, swap still being
allowed, and PID limits not applied. Observability answers "did throttling happen?"; it does not
answer "was the limit I asked for the limit the kernel enforced?".

## Non-redundancy against the existing Baysöz Labs inventory

The closest existing projects are deliberately different:

- `baysoz-composelattice` gates Compose dependency/readiness semantics, not resource-limit
  propagation into cgroup files.
- `baysoz-disruption-oracle` analyses PDB budgets and drain sequences, not CPU/memory/PID
  enforcement.
- `baysoz-metriccanon`, `baysoz-queryoracle` and `baysoz-cardinalis` validate telemetry semantics;
  they consume throttling counters at most as data, never as conformance evidence.
- `baysoz-admissioncel` and `baysoz-contractlattice` validate admission rules and OpenAPI
  contracts, not declared→configured→enforced numeric equivalence.
- `baysoz-archivebound`, `baysoz-provenancegate` and `envpair`/`envlens` address entirely
  different domains.

No existing repository performs cgroup v2 limit conformance, CPU quota/period normalization,
MemoryQoS `memory.high` derivation, in-place resize drift detection, PID limit proof or
declared/configured/enforced three-way reconciliation.

## Selection

`baysoz-limitproof` — Python 3.13+, `uv`, PyYAML only, zero services and zero local models. It is
a deep production CLI/library with 16 rules, strict adversarial input handling, SARIF output,
real file collectors and an offline rule engine. It targets the 2026–2027 cgroup v2 migration
pain point with evidence that is checkable in CI without a cluster or a daemon.

Maintainer: Baysöz Labs <baysozlabs@proton.me>
