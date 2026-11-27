# PLAN — Baysöz Labs <baysozlabs@proton.me>

## Phase 1 — Selection (complete)

- Inspected the 45-repository inventory and mined live GitHub repositories and issues.
- Selected cgroup v2 declared→configured→enforced limit conformance as a non-redundant,
  high-impact 2026–2027 platform gap. Evidence is recorded in
  [docs/MARKET_RESEARCH.md](docs/MARKET_RESEARCH.md).

## Phase 2 — Implementation (complete)

- Python 3.13+ package with `uv`, PyYAML as the only runtime dependency.
- `collect` from Kubernetes manifests, Compose files, `docker inspect` JSON and cgroup v2
  filesystem snapshots; `scan` with text/JSON/SARIF output; `rules` listing.
- Sixteen deterministic rules with explicit expected/actual evidence and fail-closed defaults.
- Strict input validation, bounded YAML parsing and no network/services/LLMs.

## Phase 3 — Quality gates (complete)

```bash
# Baysöz Labs <baysozlabs@proton.me>
uv venv && uv pip install -e . && uv pip install pytest
uv run pytest -q
ruff check --select E,F,W,S,B .
semgrep --config p/default --error .
```

All tests pass and both static/security scanners report zero findings before release.

## Phase 4 — Supreme Grand Jury Tribunal (complete)

The tribunal executes the built CLI against live adversarial inputs: a Kubernetes manifest with
in-place resize drift and an oversized CPU quota, a Compose service with missing runtime evidence,
a `docker inspect` object with invalid memory reservation and hostile values, strict JSON with
duplicate keys and `NaN`, a YAML alias-expansion probe, and a real cgroup-style counter snapshot.
Each juror requires:

1. no hallucinated value — every reported number is derived from an input file,
2. no stub — every listed rule executes and is covered by a test,
3. no silent failure — malformed evidence exits 2 with an attributable message,
4. no network or service dependency,
5. unanimous PASS across text, JSON and SARIF renderers.

Results are recorded in [docs/TRIBUNAL.md](docs/TRIBUNAL.md).

## Phase 5 — Release (complete)

- Public repository `yazilimbaysoz-svg/baysoz-limitproof` with topics and crisp description.
- Machine-readable showcase result written to the designated `.factory-result.json` only.

Baysöz Labs <baysozlabs@proton.me>
