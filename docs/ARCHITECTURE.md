# Architecture — Baysöz Labs <baysozlabs@proton.me>

## Layered design

```
local files (manifests / compose / inspect / cgroup)
        │
        ▼
parsers.py   bounded JSON + YAML, duplicate-key rejection, unit normalization
        │
        ▼
model.py     immutable, strictly validated Declared / Configured / Enforced dataclasses
        │
        ▼
engine.py    16 pure rules, explicit expected/actual, stable sort order
        │
        ▼
render.py    text / JSON / SARIF 2.1.0
        │
        ▼
cli.py       scan / collect / rules, exit codes 0/1/2
```

Maintainer: Baysöz Labs <baysozlabs@proton.me>

## Module responsibilities

- `units.py` converts Kubernetes quantities (`500m`, `256Mi`, `0.5`), Docker `NanoCpus` and
  cgroup `cpu.max` quota/period pairs into exact integer millicores and bytes using `Decimal`.
  Unsupported suffixes, NaN/infinity, negative and out-of-range quantities are rejected.
- `parsers.py` reads only local paths. YAML aliases are rejected and node count is capped at
  50,000 to defeat expansion; mappings may not repeat keys; JSON constants and duplicate keys
  are rejected.
  Kubernetes multi-document parsing covers Pods, Deployments, StatefulSets, DaemonSets, Jobs,
  CronJobs and ReplicaSets, including `initContainers` and spec/status resize data.
- `model.py` rejects unknown fields and conflicting duplicate evidence instead of guessing.
  QoS is derived from requests and limits when not explicitly supplied.
- `engine.py` implements pure functions over the three layers. It never performs I/O and never
  mutates input. Output order is `(workload id, rule id, message)` for reproducible CI diffs.
- `render.py` emits SARIF with rule metadata, expected/actual properties and source locations;
  text and JSON renderers use the same summary counters.
- `cli.py` wires the pipeline, maps invalid input to exit code 2 and policy failures to 1.

## Determinism and trust

No timestamps, random identifiers, network calls, environment reads, subprocesses or local models
are used. The same bundle always produces byte-identical reports. Missing enforcement evidence is
a fail-closed error under the default policy (`require_cgroup_evidence=true`). The tool never
claims a limit is enforced unless a cgroup snapshot proves the numeric value.

## Rule families

| Range | Family |
| --- | --- |
| LP001–LP003 | Evidence completeness (declared, configured, enforced) |
| LP004–LP006 | CPU quota width, canonical period/quota |
| LP007–LP010 | `memory.max`, `memory.high` and kubelet MemoryQoS factor |
| LP011 | `pids.max` proof |
| LP012 | In-place resize spec/status drift |
| LP013–LP014 | Cumulative throttle and OOM evidence |
| LP015–LP016 | Runtime drift and soft/hard memory ordering |

## Extension points

New collectors produce partial `Workload` objects and are merged through `merge_workloads`;
new checks are pure functions in `engine.py` with an entry in `RULES`. Both paths are covered by
tests before release.

Baysöz Labs <baysozlabs@proton.me>
