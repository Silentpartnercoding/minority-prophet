# Reuse binding controls (Appendix A.10 companions)

Contribution: Muntaser Syed. These three deterministic, synthetic cases build on V10 and the explicit-reuse arm proposed by Minik Kim. The existing checker and original vectors/results are unchanged. This is an exploratory fixture contribution, not a canonical research result, independent validation, deployment claim or implementation-conformance suite; the fixture's public integrity marker is not a digital signature.

| Case | Difference from MS-RB-00 | Expected |
|---|---|---|
| MS-RB-00 | None; authentic prior A receipt, declared reuse, interrupted B | Reused A evidence separately recorded; B outcome and completeness indeterminate, fresh false |
| MS-RB-01 | Only declared source run changed | No reusedEvidence; B outcome and completeness indeterminate, fresh false |
| MS-RB-02 | Only declared source observation-boundary end changed | No reusedEvidence; B outcome and completeness indeterminate, fresh false |

The original prior receipt stays unchanged and passes the existing fixture integrity check in every arm. The positive control also catches an evaluator that rejects all reuse. No case credits the incomplete current attempt as a fresh exercise.

Run from the repository root with Python 3.10 or newer (standard library only):

```sh
python3 research/verifier-evidence/contributed/muntaser-reuse-binding/verify.py
```

The runner imports the existing `research/verifier-evidence/vectors_04.py` without changing it, verifies that each negative case differs by exactly one field, and compares the complete actual output against predeclared records in `cases.json`. Tested against upstream main at `cedb40bd8bda9b5d609b5dbe328bace62a657012`.
