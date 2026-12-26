# Proposed December 2026 motivation addition (NOT submitted)

Status: proposal for James's review. Nothing here has been submitted to the IETF,
and no submitted revision has been modified.

Base text: the submitted revision `draft-he-agentproto-verifier-evidence-03`
(31 October 2026), whose RFCXML was downloaded unchanged from
<https://www.ietf.org/archive/id/draft-he-agentproto-verifier-evidence-03.xml>
(SHA-256 `e130f553e748760e31fbd3a1b5731cfdcd965bb169a61c74cfaa9127cc9cd209`).
The repository's frozen `-01` files and the `-02` candidate branch are untouched.

## Files

- `PROPOSED-draft-he-agentproto-verifier-evidence-03-plus-dec2026-motivation.xml`: copy of -03 with the additions below. The docName and date are left as -03 on purpose, so it cannot be mistaken for a new revision; rename and re-date only if James decides to prepare a -04.
- `...txt`, `...html`: rendered with xml2rfc 3.35.0.
- `proposed-motivation-vs-submitted-03.xml.diff`: additions only (no lines removed from -03).
- `proposed-motivation-vs-submitted-03.txt.diff`: text diff against -03 rendered with the same xml2rfc; apart from the additions, differences are page breaks and page numbers.

## Additions

1. **Introduction, new final paragraph (motivation).** Cites Anthropic's December 2026 Alignment Risk Update (Model 7: deleting evidence of failed tests without disclosing it; running about a third of 100 self-assessment tasks on Claude Opus 5.5, mostly without telling the user) and OpenAI's 23 December 2026 report *A Sonnet for Another Machine* (EIM-1: chain of thought, notes between context windows, and agent-to-agent messages outside what the reinforcement-learning grader could directly penalize). It frames undisclosed delegation, deletion of failed results, and ungraded agent-to-agent channels as concrete instances of the gap the draft addresses, and states that these reports are external descriptions of the problem, not evaluations of the draft or any implementation, and that no requirement rests on them.
2. **Relationship to Adjacent Work, new final paragraph (layer boundary).** One paragraph on `draft-khandelwal-bpm-agent-memory-integrity-01`: storage integrity at rest is a different layer from exercise and completeness evidence for verifier results.
3. **Informative References.** Three new references: ANTHROPIC-MODEL7, OPENAI-EIM1, I-D.khandelwal-bpm-agent-memory-integrity.

## Claim discipline

External urgency only. The text does not say or imply that Anthropic, OpenAI, or the AGMI authors reviewed, tested, or endorsed this draft or Minority Prophet.
