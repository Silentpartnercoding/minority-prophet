# Copy-collapse fixtures

These files exercise the receipt check. They are exploratory fixtures. They are
not canonical results, not signed packets, and not a grant of authority.

The check walks recorded parents the way `rootsOf` does in
`formal/lean/MinorityProphetCore/Defs.lean`. A receipt with a recorded parent
is a copy. `Copy.addCopy_rootSet` says that copy is not a new root. The printed
`independent_root_count` is the number of distinct roots. `input_count` is the
number of receipts. Copies that share a root are listed together.

```bash
python -m provenance.copy_collapse \
  provenance/fixtures/copy-collapse/amep-worked-case-1.json \
  provenance/fixtures/copy-collapse/wex-many-nodes-one-controller.json
```

Generic lists, the same three cases the Lean module evaluates:

```bash
python -m provenance.copy_collapse \
  provenance/fixtures/copy-collapse/five-copies-one-root.json \
  provenance/fixtures/copy-collapse/five-distinct-roots.json \
  provenance/fixtures/copy-collapse/mixed-two-roots.json
```

From `formal/lean`, after `lake build`, the generic lists also run as:

```bash
lake exe copycollapse \
  ../../provenance/fixtures/copy-collapse/five-copies-one-root.json
```

The Lake executable reads `{"items":[{"id","parents"}]}` or a bare array of
those objects. It does not normalize AMEP or Agent WEX packets. The Python
module does, then applies the same walk.

## AMEP / Staford Titus

`amep-worked-case-1.json` is a minimal session in the shape of the public AMEP
spec (`stafordtituss/amep`, `spec/amep-v0.2.md`), not a packet from that
repository.

- Section 5.3: a claim set carries `grants`, a list of `{actions, resources}`
  products, or plain `actions` and `resources`, which are one grant. The
  fixture repeats the `fs.read` product, so the table has 4 rows and the set
  of products has 3. Those two numbers are printed as `grant_table_rows` and
  `distinct_grant_pairs`. They describe the claim set. They are not evidence
  roots.
- Section 6: action and resource patterns (`fs.read`, `repo:…/*`, and the
  other canonical forms) are the contents of that one mandate.
- An invocation's `authority_ref` is a recorded parent edge to the mandate.
  An effect's and a call statement's `invocation` is a parent edge to that
  invocation. Call statements are AMEP section 5.14, which the IETF draft
  `draft-stafordtituss-agentic-mandate-evidence` discusses in its section 6.
- Cited-grant reading: 10 records, or 4 grant rows, or 3 invocations that name
  the mandate. Set-based copy-collapse: 1 root, `scope-FIN-3678`.

The session outline follows the public worked example
`interop/jfrog-ape/make_examples.py` (`scope-FIN-3678`). Proof objects are
omitted. This check does not verify signatures.

### Dropping a real packet in

Live AMEP suites are published by `stafordtituss/amep` (vectors on GitHub, and
the preprint linked from that repo's `CITATION.cff` / Zenodo metadata). They
are not copied into this repository.

Put a packet JSON next to these fixtures, or anywhere else, and pass that path.
Accepted shapes:

- `{"records": [ { "id", "kind", ... } ]}`
- an AMEP packet object with `mandates`, `delegations`, `invocations`,
  `effects`, `call_statements`, and `forwardings`

Parent mapping:

| Record | Parent field | Root walk |
|---|---|---|
| `mandate` | none | the mandate id is a root |
| `delegation` | `parent` | the parent mandate or delegation |
| `invocation` | `authority_ref`, then `derived_from` | the cited grant, plus any derived invocations |
| `effect`, `call_statement`, `forwarding` | `invocation` | that invocation's root |

`authority_digest` is not used as a parent. The spec's citation edge that this
walk can follow inside one packet is `authority_ref`. A record with no parent
field of the kind above is its own root, which is the unrecorded-copy case in
`Copy.lean`: a copy that does not record its parent counts as a root.

Do not commit live signatures, private keys, or identifying field data.

## Agent WEX

`wex-many-nodes-one-controller.json` follows the public collapse rule in
`agentwex/agentwex` `conformance/collapse/`: observations collapse to one root
per controller group. Signed-node and participant counts are not the root
count. Five nodes, two participants, one `controllerGroupId` → 1 root.

Route-comp fields from `working-route-comp-v0.3.schema.json` are carried on the
first observation so the mapping is visible. Placeholder signatures are not
checked and must not be read as attestations.

| WEX field | Role in this check |
|---|---|
| `controllerGroupId` (non-empty) | recorded root. This is the support cut in the published collapse vectors |
| `controllerGroupId: null` | the node is its own controller: root is `nodeId`, else `attestation.keyId` |
| `provenanceRootId` | root only when `controllerGroupId` is absent |
| `nodeId` | distinguishes receipts; root only in the unmapped or provenance-absent cases above |
| `attestation.keyId` | signing node. Not a root when a controller group is set. Used as the node id when `nodeId` is absent |
| `participantId` | ignored. Two participants in one controller group stay one root |

A second receipt from the same node refreshes nothing in this count: both
receipts are copies of that node's controller root.

Real JSONL from a node can be wrapped as `{"observations":[ ... ]}` or
`{"receipts":[ ... ]}` without adding signatures to git.
