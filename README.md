# Minority Prophet

<!-- mp-status: {"id":"repository-readme","class":"current","asOf":"2026-10-19","replacement":null,"immutable":false,"theorems":["T1","T2","DR1","DR2","DR3","U1"],"researchRecords":[],"describesMechanisms":["recorded_graph_roots","bounded_root_issuance","recorded_dependence_robust_settlement"],"recommendedMechanisms":["recorded_graph_roots","bounded_root_issuance","recorded_dependence_robust_settlement"]} -->

**For side-consistent claim graphs with unchanged assertions and the same root
set, changing non-root lineage cannot change the root-counting verdict.**

Run the offline illustration and bounded checks (Git, Make, Python 3.11+):

```bash
git clone https://github.com/Silentpartnercoding/minority-prophet.git
cd minority-prophet
make demo
```

Expected summary, alongside the commit SHA, worktree state, UTC time, and individual checks:

```text
PASS: 3 citations resolve to 1 declared root (constructed fixture)
PASS: bounded immunity checks and negative controls (6 checks)
```

[Archived paper PDF v1.2.0](https://github.com/Silentpartnercoding/minority-prophet/releases/download/paper-v1.2.0/minority-prophet-peer-review-v1.2.0.pdf) ·
[Formal proof and assumptions](formal/PROOFS.md) ·
[Exact check and failure conditions](docs/CHECK.md) ·
[Report a reproduction](REPRODUCTIONS.md)

[![CI](https://github.com/Silentpartnercoding/minority-prophet/actions/workflows/ci.yml/badge.svg)](https://github.com/Silentpartnercoding/minority-prophet/actions/workflows/ci.yml)

No setup, credentials, model calls, or network access are needed after cloning.
Lineage accuracy among non-roots is not load-bearing; root integrity and side
separation are, with assertions fixed. The citation illustration supplies its
root IDs explicitly. The bounded checks exercise existing forest-model tests
and negative controls; the general DAG theorem requires the separate Lean build.
They establish neither provenance recovery nor real-world truth.

Five agents repeating one source are still one source. Minority Prophet is a
research project, benchmark, and deterministic evidence-structure engine for
testing whether independently generated minority evidence survives a copied
majority in controlled worlds.

It does **not** decide truth, certify sources, or authorize actions. It counts
recorded evidence roots, preserves uncertainty, and exposes where the answer
depends on missing or unreliable lineage.

## Start here

| If you want to… | Go to… |
|---|---|
| Understand the idea in five minutes | [Public claims](PUBLIC-CLAIMS.md) |
| Understand the canonical evidence objects | [Evidence model](docs/evidence/MODEL.md) |
| See exactly what is proved, measured, and still unknown | [Evidence status](docs/evidence/STATUS.md) |
| Trace a claim to its proof, its limits, and its date | [Provenance](PROVENANCE.md) |
| Run the benchmark or engine | [Using Minority Prophet](docs/use/README.md) |
| Inspect the research and preserved results | [Research map](docs/research/README.md) |
| Understand the components and boundaries | [Architecture map](docs/architecture/README.md) |
| Audit claim-to-evidence alignment | [Evidence map](docs/evidence/README.md) |
| Contribute | [Contributor guide](docs/contributing/README.md) |
| Find anything else | [Complete repository map](docs/repository-map.md) |

The [documentation hub](docs/README.md) explains which files are introductions,
which are current sources of truth, and which are immutable historical records.

## The core invariant

> A recorded copy must not gain a new vote.

Photocopying one witness statement does not create more witnesses. In a copied
majority, naive voting sees five votes against one. Root-aware aggregation sees
one recorded root against one recorded root. Because the record alone cannot
establish whether either is an independent observation, it reports the
unresolved structure instead of manufacturing confidence.

This guarantee is conditional. Roots must not be freely forged, opposing claims
must not be merged, and missing lineage must remain unknown. Root identity can
also be [decision-relative](research/decision-relative-independence/README.md):
separate machines may be treated as distinct under a declared compatibility-error
model while sharing one controller under an operator-consensus error model.

## What exists today

| Surface | What it is | Maturity |
|---|---|---|
| [Synthetic benchmark](benchmark/) | Copied-majority worlds and evaluation metrics | Research implementation |
| [Aggregation methods](aggregation/) | Majority, weighted, root-aware, and experimental comparators | Mixed; see each experiment |
| [Provenance graph](provenance/) | Evidence ancestry and root-counting primitives | Tested reference implementation |
| [Formal model](formal/) | Lean proofs and theorem/claim scope | Compiled, narrowly scoped proofs |
| [Research records](research/records/) | Content-bound lifecycle records for experiments | Canonical registry mechanism |
| [Engine runtime](evaluations/multi-model-v1/) | Provider-neutral, read-only MCP/HTTP analysis service | Reference runtime |
| [Website and dashboard](website/) | Public explanation and result views | Public interface |

The shortest honest status is: narrow invariants are proved; large synthetic and
bibliographic measurements exist; real-world provenance recovery and general
truth discovery are **not** established. Weighting sources by competence did not
survive a preregistered adversary and is closed rather than solved, and choosing
the decision-relevant independence cut did not beat every fixed cut in its
preregistered test. See [Evidence status](docs/evidence/STATUS.md)
and [Public claims](PUBLIC-CLAIMS.md) before quoting results.

## Further use

Benchmark, read-only MCP/HTTP engine, full verification, and Node setup commands
are in [Using Minority Prophet](docs/use/README.md). These serve different tasks;
none is required for the headline demo.

For the separate protocol-mapping artifact, see the
[verifier matrix's pinned-source rerun](https://github.com/Silentpartnercoding/agent-security-verifier-matrix#run).
Its results and external reproductions do not validate MP's immunity theorem.

## Research discipline

Negative, incomplete, superseded, and adverse results remain visible. Current
claim authority comes from the [canonical record registry](CANONICAL-RECORDS.md),
[claim-to-record ledger](EVIDENCE-ALIGNMENT.md), and machine-readable
[research records](research/records/), not from how prominent or recent a file
looks.

The current manuscript is available through the stable
[current-paper entry point](papers/00-CURRENT-PAPER.md). Every research
hypothesis must state a null, metric, failure condition, and success condition.

## Project boundaries

Minority Prophet assesses evidence dependence. It does not replace:

- identity, authorization, or action policy;
- world-state verification;
- general agent observability;
- a truth oracle; or
- human judgment about the consequences of acting.

Those boundaries and the relationship to Gate, Border, AgentWEX, and a possible
larger epistemic stack are documented in [System architecture](SYSTEM-ARCHITECTURE.md).

Licensed under the [Apache License 2.0](LICENSE). See [NOTICE](NOTICE) and
[contributors](CONTRIBUTORS.md).
