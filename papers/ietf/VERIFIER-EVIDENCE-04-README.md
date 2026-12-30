# Verifier-evidence -04 candidate

Revision candidate dated 29 December 2026, for the author's review.
It has not been submitted to the IETF.

- `draft-he-agentproto-verifier-evidence-03.xml` is the published -03 source,
  included as the baseline.
- `draft-he-agentproto-verifier-evidence-04.xml`, `.txt`, and `.html` contain
  the candidate and its renderings, built with xml2rfc 3.35.0.
- `draft-he-agentproto-verifier-evidence-03-to-04.xml.diff` records the source changes.
- The existing submission manifest and `-01` package remain unchanged.

From the repository root:

```text
xml2rfc --text --out papers/ietf/draft-he-agentproto-verifier-evidence-04.txt papers/ietf/draft-he-agentproto-verifier-evidence-04.xml
xml2rfc --html --out papers/ietf/draft-he-agentproto-verifier-evidence-04.html papers/ietf/draft-he-agentproto-verifier-evidence-04.xml
python3 research/verifier-evidence/vectors_04.py
python3 -m pytest -q tests/test_verifier_evidence_04.py tests/test_agentproto_verifier_evidence_draft.py tests/test_verifier_evidence.py
```

The new vectors are illustrative fixtures. The original executable vectors and
their results remain unchanged.
