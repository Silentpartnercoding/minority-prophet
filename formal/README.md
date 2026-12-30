# Formal model

Start with these files:

1. [`CLAIM-SCOPE.md`](CLAIM-SCOPE.md) — what the proofs establish and do not
   establish.
2. [`PROOFS.md`](PROOFS.md) — readable statements, assumptions, corrections,
   and reproduction guidance.
3. [`THEOREM-LEDGER.json`](THEOREM-LEDGER.json) — machine-readable theorem
   status.
4. [`lean/`](lean/) — pinned Lean 4 source and Mathlib dependency.

[`COUNTEREXAMPLES.md`](COUNTEREXAMPLES.md) preserves failed formulations and
boundary cases. [`DEFINITION-AUDIT.md`](DEFINITION-AUDIT.md) and
[`EXTENSION-SOCKETS.md`](EXTENSION-SOCKETS.md) cover definition and extension
work. `MinorityProphetV2.lean` is preserved historical source; the current
compiled package is under `lean/`.

Formal compilation proves narrow statements under explicit assumptions. It
does not certify real root identity, causal independence, or deployment safety.

`lean/MinorityProphetCore/CopyCollapse.lean` turns `rootSet.card` into a
receipt check. `addCopy_root_card` is `Copy.addCopy_rootSet` as a count: a
recorded copy does not add a root. The file also recalls
`RootIdentity.clique_indep_one` and `path_indep_two`, so a total lineage
collapses and a parentless path does not. `lake exe copycollapse` runs that
walk on a generic JSON list. AMEP and Agent WEX packets are normalized by
`python -m provenance.copy_collapse`; see
[`provenance/fixtures/copy-collapse/README.md`](../provenance/fixtures/copy-collapse/README.md).
