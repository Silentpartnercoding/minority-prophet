# Verifier-evidence companion schema and synthetic vectors

Contribution: [Duola](https://github.com/duolaAmengweb3). License: Apache-2.0 (matching the repository root `LICENSE`).

This directory adds an exploratory JSON Schema Draft 2020-12 record schema, 21 deterministic synthetic cases, and a pure-stdlib validator aligned with the **repository `-04` snapshot** (`papers/ietf/draft-he-agentproto-verifier-evidence-04.txt` at commit `cedb40bd8bda9b5d609b5dbe328bace62a657012`, SHA-256 `311b46401b1b6794c687d473fb118d6eb841b16c1bc34e9ee1e0f8d1422b0e0f`, Sections 3, 5–9 and Appendices A.7–A.9) and planned `-05` drafting notes from public `agentproto` mailing-list replies ([attempt time](https://mailarchive.ietf.org/arch/msg/agentproto/DFyVp9OztITxLsR3nX1jBjF1sYo/), [attempt/framing/reuse](https://mailarchive.ietf.org/arch/msg/agentproto/MpKwKm9dKrhkhkC1ObkhXaBglJg/)).

## Source mapping between repository `-04` and IETF-published `-04`

The two texts sharing the `-04` filename differ in appendix layout:

| Topic | Repository `-04` snapshot (`cedb40bd...`) | IETF-published `-04` (`f3e78128...`) |
|---|---|---|
| Two-rule shadowing | Appendix A.6 | Appendix A.6 |
| Unreachable verifier & multi-field envelopes | Appendix A.7 | Section 5, Section 7, Appendix C |
| Mid-stream truncation under HTTP 200 | Appendix A.8 | Section 8, Appendix C |
| Prior-run artifact in reused output directory | Appendix A.9 | Section 9, Appendix B |
| Matched runs with different observation coverage | Appendix A.10 | Not in A.1–A.6 (Appendix B covers reused dir) |

Notes on `-05` (such as recording evaluator attempt time separately from verifier check time) refer to planned updates described in public mailing-list replies, not a published specification.

## Scope and boundaries

- **Same-party synthetic fixtures:** constructed and verified by the same contributor. The `expectations_declared_before_run: true` metadata field is a local fixture-contract flag, not independent proof of pre-run commitment ordering.
- Not a conformance suite, not independent implementation verification, not deployment evidence, and not cryptographic signatures.
- No wire protocol format or normative encoding is proposed.
- Existing `research/verifier-evidence/vectors.py`, `vectors_04.py`, `run_vectors.py`, `results.json`, and `results-04.json` are untouched.
- **Relationship to PR #255 and upstream vectors:** path and specific control overlap with open PR #255 (`research/verifier-evidence/contributed/muntaser-reuse-binding/`, explicit Run C reuse binding controls `MS-RB-00`–`MS-RB-02`) is zero. Thematic overlap with upstream `vectors_04.py` (`V7`–`V10`) exists by design; this package adds an explicit companion schema, timestamp-separation rules, two-rule shadow entailment checks, full current-run binding checks, and consistency checks on self-reported verdict fields. It does not implement PR #255's explicit reuse policy.

## Validation layers and schema semantics

`verify.py` separates three explicit validation layers:

1. **Suite metadata contract** (`validate_suite_metadata`): top-level metadata keys, unique required case IDs (`DVE-01`–`DVE-21`), and strict `expectations_declared_before_run is True`.
2. **JSON Schema Draft 2020-12 subset** (`validate_schema`): enforces every keyword used in `schema.json` (`anyOf`, `allOf`, `if`/`then`, `not`, `const`, `enum`, etc.). `integer` accepts integer-valued finite JSON numbers (e.g., `5000.0`) and rejects booleans and fractional floats; `pattern` uses search semantics matching Draft 2020-12. Timestamp patterns include `(?!\n)` so trailing newlines are rejected under both ECMA-262 and Python `re.search`.
3. **Additional semantic checks beyond pure Draft 2020-12**:
   - RFC 3339 UTC calendar validation (rejecting e.g. `2026-02-30T00:00:00Z`) and timestamp role separation (`evaluator_attempt_at` vs `verifier_checked_at` vs `record_produced_at`). Cross-field clock ordering (e.g. `evaluator_attempt_at <= record_produced_at`) is intentionally not enforced as a hard rule because distributed clocks can skew.
   - Single-layer `transport` mutual exclusion: any framing failure (`framing_complete=false`, `end_observed=false`, `records_valid=false`, or `declared_records != received_records`) is forbidden alongside `verifier_unreachable` or `transport_error`.
   - Full 6-field current-run `artifact_binding` equality (`run`, `check`, `checkRevision`, `inputVersion`, `observationBoundary.start`, `observationBoundary.end`).
   - Mechanical two-rule `shadow_evidence` entailment check over the integer domain; insufficient proof downgrades to `implemented-unexercised` rather than echoing `shadowed-unreachable`.
   - Strict declared-vs-computed consistency: all self-reported conclusion fields in `record.attempt` (`outcome`, `annotation`, `exercised`, `counts_toward_pair_coverage`, `rule_id`) must match the verdict computed from raw observations.

## Timestamp separation

- `attempt.evaluator_attempt_at`: RFC 3339 UTC time recorded by the evaluator when attempting to reach the verifier. Required when `annotation` is `verifier_unreachable`.
- `attempt.verifier_checked_at`: RFC 3339 UTC time when the verifier executed the check. Required for `satisfied`, `unsatisfied`, and `shadowed-unreachable`; must be `null` for `verifier_unreachable` and `not-evaluated`.
- `attempt.record_produced_at`: RFC 3339 UTC time when the evaluation record was produced. Required for `not-evaluated` per Section 6 (where `attempt_id`, `evaluator_attempt_at`, `verifier_checked_at`, `deadline_ms`, and `transport_error` must all be `null`).

## Cases

| Track | Cases | Coverage |
|---|---|---|
| Host exit, HTTP 200, truncation, envelopes | `DVE-01`–`DVE-10` | Healthy baseline; truthy error under `exit 0`/HTTP 200 (well-formed and malformed sibling); benign falsy sentinels (`false`, `0`, `""`, `{}`); malformed sibling with `null` error; mid-stream truncation (`end_observed=false`, mutually exclusive with `verifier_unreachable`); observer/flush failure hidden behind `exit 0`. |
| Attempt-scoped `verifier_unreachable` | `DVE-11`–`DVE-15` | Single timeout and retried unreachable attempt folded under one `attempt_id` (both require `evaluator_attempt_at`, forbid `verifier_checked_at`, carry `deadline_ms` and `transport_error`, and add zero pair coverage); contrasting reachable attempt under the same `checkRevision`; `not-evaluated` (unattempted); `shadowed-unreachable` with verified two-rule integer-domain entailment proof (`RULE-EARLY-REJECT-LT-10` before `RULE-LATE-CHECK-LT-5`). |
| Reused output directory residue | `DVE-16`–`DVE-19` | Run B with its own complete artifact and full 6-field binding alongside prior Run A residue; Run B missing its artifact; Run B failed/disconnected; Run B incomplete artifact. No reuse declared (`reuse_declared_before_run=false`, `reuse_permitted=false`). |
| Truthy error with incomplete run | `DVE-20`–`DVE-21` | Local truthy error preserved (`envelope_error_observed=true`) while completeness, freshness, and pair coverage stay `indeterminate`/`false` when the current run failed, observer/flush failed, or the artifact is corrupted/mismatched. |

## Reproduce

Run from the repository root with Python 3.10 or newer (standard library only):

```sh
python3 -B research/verifier-evidence/contributed/duola-verifier-evidence/verify.py
python3 -B -m unittest tests.test_verifier_evidence tests.test_verifier_evidence_04
```

`verify.py` validates suite metadata, every keyword used in `schema.json`, all 21 cases (including strict consistency between declared `record.attempt` fields and computed verdicts), 7 degenerate-checker contrasts, 49 mutation and Draft 2020-12 parity checks (including arbitrary-precision integer handling and the full `{proven, insufficient} x {truthy_error, no_error} x {sibling_ok, sibling_malformed}` shadow matrix), and a read-only byte-identity check of `vectors_04.py` against `results-04.json`.

Tested against upstream `main` at `cedb40bd8bda9b5d609b5dbe328bace62a657012`.
