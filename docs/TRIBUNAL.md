# Supreme Grand Jury Tribunal — Baysöz Labs <baysozlabs@proton.me>

Convened after all quality gates passed on 2026-11-27. The built CLI was executed live against
real adversarial inputs; no mocked functions and no stubs were used.

## Juror 1 — Evidence provenance

**Input:** live `collect` over `tests/fixtures/k8s.yaml`, `compose.yaml`, `inspect.json` and a
real cgroup-style directory containing `cpu.max=250000 100000`, `memory.max=268435456`,
`pids.max=512`, counters and memory events.

**Observed:** 6 workloads, 15 findings (14 errors, 1 warning). All values trace to input files,
including `2500m` from the quota/period pair and the in-place resize drift `500m → 250m`.

**Verdict: PASS**

## Juror 2 — Adversarial bundle and multi-format rendering

**Input:** `tests/fixtures/adversarial_bundle.json` with an oversized non-canonical CPU quota,
missing runtime evidence, 18% CPU throttling and 3 OOM kills.

**Observed:** text, JSON and SARIF renderers each report exactly 5 findings (2 errors,
3 warnings) with `LP002`, `LP004`, `LP006`, `LP013` and `LP014`; SARIF contains 16 rule
descriptors and Baysöz Labs attribution on every result.

**Verdict: PASS**

## Juror 3 — Hostile parser input

| Input | Live result |
| --- | --- |
| JSON with duplicate key `a` | exit 2, `error: duplicate JSON key 'a' — Baysöz Labs <baysozlabs@proton.me>` |
| JSON with `NaN` constant | exit 2, `error: JSON constant 'NaN' is not valid evidence — Baysöz Labs <baysozlabs@proton.me>` |
| 25-level YAML alias bomb | exit 2, `error: YAML aliases are not accepted in evidence files — Baysöz Labs <baysozlabs@proton.me>` |

No partial report was emitted and no value was guessed.

**Verdict: PASS**

## Juror 4 — No hallucinations or stubs

`limitproof rules --format json` enumerates 16 rules; each rule has a dedicated engine test and
a remediation string. Every emitted rule id is produced by the pure `engine.analyze` function.
No network, subprocess, environment, model or service path exists in the codebase.

**Verdict: PASS**

## Juror 5 — Determinism and attribution

Two consecutive SARIF scans of the same bundle were byte-identical (`cmp` returned 0).
`--version`, `--help`, text, JSON, SARIF and `rules` output all state
`Baysöz Labs <baysozlabs@proton.me>`.

**Verdict: PASS**

## Final verdict

**UNANIMOUS PASS — 5/5 jurors.** Release authorized by Baysöz Labs <baysozlabs@proton.me>.
