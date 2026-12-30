#!/usr/bin/env python3
"""Count independent roots after copy-collapse.

The walk is `rootsOf` from ``formal/lean/MinorityProphetCore/Defs.lean``:
a receipt with no recorded parents is its own root; a receipt with parents
contributes only the roots of those parents. The number reported is the
cardinality of that root set. ``Copy.addCopy_rootSet`` (and
``addCopy_root_card`` in ``CopyCollapse.lean``) shows a recorded copy does not
change it. Five copies of one root stay 1, five parentless receipts stay 5.

``RootIdentity.clique_indep_one`` is the independent-set form of the one-lineage
case. ``path_indep_two`` is why a path of receipts with no parent edges is not
merged: this check does not take the transitive closure of a non-parent
relation, and it does not score confidence.

A parent id that is not itself a receipt is a materialized source root, as
``provenance/graph.py`` does for ``read_from``. Cycles are refused. A number is
not returned for a cyclic input.

Lane: exploratory adapter. Fixture packets are not canonical evidence and do
not authorize an action.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Mapping

from provenance.graph import CycleError, canonical_reference

AMEP_LIST_KEYS = (
    "mandates",
    "delegations",
    "invocations",
    "effects",
    "call_statements",
    "forwardings",
)

_KIND_FROM_KEY = {
    "mandates": "mandate",
    "delegations": "delegation",
    "invocations": "invocation",
    "effects": "effect",
    "call_statements": "call_statement",
    "forwardings": "forwarding",
}


@dataclass(frozen=True)
class Receipt:
    """One evidence item. `parents` are recorded copy or citation edges."""

    id: str
    parents: tuple[str, ...]


@dataclass(frozen=True)
class Report:
    input_count: int
    independent_root_count: int
    groups: tuple[tuple[str, tuple[str, ...]], ...]
    grant_table_rows: int | None = None
    distinct_grant_pairs: int | None = None


def source_node_id(reference: str) -> str:
    """Match ``provenance.graph._source_node_id`` so DOI aliases share a root."""

    canon = canonical_reference(reference)
    if not canon and not (reference or "").strip():
        raise ValueError("empty read_from reference")
    return f"source:{canon or reference.strip()}"


def roots_of(
    index: Mapping[str, Receipt],
    item_id: str,
    cache: dict[str, tuple[str, ...]],
    stack: list[str],
) -> tuple[str, ...]:
    """`Defs.rootsOf` on receipt ids, with a cycle stack and a memo.

    Missing ids are materialized roots. A receipt is not a root when it has a
    recorded parent; only the parents' roots are returned.
    """

    cached = cache.get(item_id)
    if cached is not None:
        return cached
    if item_id in stack:
        start = stack.index(item_id)
        cycle = " -> ".join(stack[start:] + [item_id])
        raise CycleError(f"derivation cycle: {cycle}")
    item = index.get(item_id)
    if item is None or not item.parents:
        result = (item_id,)
        cache[item_id] = result
        return result
    stack.append(item_id)
    ordered: list[str] = []
    seen: set[str] = set()
    try:
        for parent in item.parents:
            for root in roots_of(index, parent, cache, stack):
                if root not in seen:
                    seen.add(root)
                    ordered.append(root)
    finally:
        stack.pop()
    result = tuple(ordered)
    cache[item_id] = result
    return result


def collapse(receipts: Iterable[Receipt], *, grant_table_rows: int | None = None,
             distinct_grant_pairs: int | None = None) -> Report:
    """Group receipts by the roots `roots_of` returns.

    `input_count` is the number of receipts (a cited-row or voice count).
    `independent_root_count` is the number of distinct roots (the set count).
    """

    items = tuple(receipts)
    seen_ids: set[str] = set()
    for item in items:
        if not item.id:
            raise ValueError("receipt id must be non-empty")
        if item.id in seen_ids:
            raise ValueError(f"duplicate receipt id: {item.id}")
        seen_ids.add(item.id)
        for parent in item.parents:
            if not isinstance(parent, str) or parent == "":
                raise ValueError(f"{item.id} has an empty parent id")
    index = {item.id: item for item in items}
    cache: dict[str, tuple[str, ...]] = {}
    groups: dict[str, list[str]] = {}
    order: list[str] = []
    for item in items:
        for root in roots_of(index, item.id, cache, []):
            if root not in groups:
                groups[root] = []
                order.append(root)
            groups[root].append(item.id)
    grouped = tuple((root, tuple(groups[root])) for root in order)
    return Report(
        input_count=len(items),
        independent_root_count=len(grouped),
        groups=grouped,
        grant_table_rows=grant_table_rows,
        distinct_grant_pairs=distinct_grant_pairs,
    )


def format_report(report: Report) -> str:
    lines = [
        f"input_count: {report.input_count}",
        f"independent_root_count: {report.independent_root_count}",
        "groups:",
    ]
    for root, items in report.groups:
        lines.append(f"- root: {root}")
        lines.append(f"  items: {', '.join(items)}")
    if report.grant_table_rows is not None:
        lines.append(f"grant_table_rows: {report.grant_table_rows}")
        lines.append(f"distinct_grant_pairs: {report.distinct_grant_pairs}")
    return "\n".join(lines) + "\n"


def _as_str_list(value: Any, label: str) -> tuple[str, ...]:
    if value is None:
        return ()
    if not isinstance(value, list) or not all(isinstance(item, str) and item for item in value):
        raise ValueError(f"{label} must be a list of non-empty strings")
    return tuple(value)


def _generic_receipt(raw: Mapping[str, Any]) -> Receipt:
    if "id" not in raw or not isinstance(raw["id"], str) or not raw["id"]:
        raise ValueError("each receipt needs a non-empty string id")
    parents = list(_as_str_list(raw.get("parents"), "parents"))
    parents.extend(_as_str_list(raw.get("copied_from"), "copied_from"))
    read_from = raw.get("read_from") or []
    if not isinstance(read_from, list):
        raise ValueError("read_from must be a list")
    for reference in read_from:
        if not isinstance(reference, str):
            raise ValueError("read_from entries must be strings")
        if reference.strip():
            parents.append(source_node_id(reference))
    return Receipt(raw["id"], tuple(parents))


def _grant_pairs(claims: Mapping[str, Any]) -> list[tuple[tuple[str, ...], tuple[str, ...]]]:
    """Section 5.3: `grants` is a list of products; plain actions and resources are one grant.

    Patterns in those products are the Section 6 canonical forms. Duplicate rows
    are one pair. This is claim-set structure, not an evidence-root count.
    """

    if "grants" in claims:
        grants = claims["grants"]
        if not isinstance(grants, list):
            raise ValueError("claims.grants must be a list")
        pairs = []
        for grant in grants:
            if not isinstance(grant, dict):
                raise ValueError("each grant must be an object")
            pairs.append((
                _as_str_list(grant.get("actions"), "grant.actions"),
                _as_str_list(grant.get("resources"), "grant.resources"),
            ))
        return pairs
    if "actions" in claims or "resources" in claims:
        return [(
            _as_str_list(claims.get("actions"), "claims.actions"),
            _as_str_list(claims.get("resources"), "claims.resources"),
        )]
    return []


def _amep_parents(raw: Mapping[str, Any]) -> tuple[str, ...]:
    kind = raw.get("kind")
    if kind == "delegation":
        parent = raw.get("parent")
        if not isinstance(parent, str) or not parent:
            raise ValueError(f"delegation {raw.get('id')} needs parent")
        return (parent,)
    if kind == "invocation":
        authority = raw.get("authority_ref")
        if not isinstance(authority, str) or not authority:
            raise ValueError(f"invocation {raw.get('id')} needs authority_ref")
        derived = list(_as_str_list(raw.get("derived_from"), "derived_from"))
        return (authority, *derived)
    if kind in {"effect", "call_statement", "forwarding"}:
        invocation = raw.get("invocation")
        if not isinstance(invocation, str) or not invocation:
            raise ValueError(f"{kind} {raw.get('id')} needs invocation")
        return (invocation,)
    if kind in {"mandate", "intent", "interpretation", "approval", "finding", "decision"}:
        return ()
    if kind is None:
        raise ValueError(f"record {raw.get('id')} has no kind")
    return ()


def _amep_receipts(records: list[Any]) -> tuple[list[Receipt], int | None, int | None]:
    receipts: list[Receipt] = []
    rows = 0
    distinct: set[tuple[tuple[str, ...], tuple[str, ...]]] = set()
    saw_claims = False
    for raw in records:
        if not isinstance(raw, dict):
            raise ValueError("AMEP records must be objects")
        if "id" not in raw or not isinstance(raw["id"], str) or not raw["id"]:
            raise ValueError("each AMEP record needs a non-empty string id")
        claims = raw.get("claims")
        if isinstance(claims, dict):
            saw_claims = True
            pairs = _grant_pairs(claims)
            rows += len(pairs)
            distinct.update(pairs)
        receipts.append(Receipt(raw["id"], _amep_parents(raw)))
    if not saw_claims:
        return receipts, None, None
    return receipts, rows, len(distinct)


def _wex_root(raw: Mapping[str, Any]) -> str:
    """Support cut from the Agent WEX collapse rule.

    `controllerGroupId`, when present and non-empty, is the recorded root.
    Null or empty means the signing node is its own controller. With no
    controller field, `provenanceRootId` is the root, then `nodeId`, then
    `attestation.keyId`. Participant id is never a root.
    """

    if "controllerGroupId" in raw and raw["controllerGroupId"]:
        return str(raw["controllerGroupId"])
    if "controllerGroupId" in raw:
        node = raw.get("nodeId") or (raw.get("attestation") or {}).get("keyId")
        if not node:
            raise ValueError("unmapped WEX observation needs nodeId or attestation.keyId")
        return str(node)
    if raw.get("provenanceRootId"):
        return str(raw["provenanceRootId"])
    if raw.get("nodeId"):
        return str(raw["nodeId"])
    key = (raw.get("attestation") or {}).get("keyId") if isinstance(raw.get("attestation"), dict) else None
    if key:
        return str(key)
    raise ValueError("WEX receipt has no controller, provenance root, or node id")


def _wex_receipts(rows: list[Any]) -> list[Receipt]:
    receipts: list[Receipt] = []
    for index, raw in enumerate(rows):
        if not isinstance(raw, dict):
            raise ValueError("WEX receipts must be objects")
        attestation = raw.get("attestation") if isinstance(raw.get("attestation"), dict) else {}
        node = raw.get("nodeId") or attestation.get("keyId") or f"receipt-{index}"
        when = raw.get("observedAt") or str(index)
        receipts.append(Receipt(f"{node}#{when}#{index}", (_wex_root(raw),)))
    return receipts


def _rows_of(document: Any) -> tuple[str, list[Any]]:
    if isinstance(document, list):
        return _classify_rows(document), document
    if not isinstance(document, dict):
        raise ValueError("receipt file must be a JSON object or array")
    if "records" in document:
        records = document["records"]
        if not isinstance(records, list):
            raise ValueError("records must be a list")
        return "amep", records
    if any(key in document for key in AMEP_LIST_KEYS):
        records = []
        for key in AMEP_LIST_KEYS:
            rows = document.get(key) or []
            if not isinstance(rows, list):
                raise ValueError(f"{key} must be a list")
            for row in rows:
                if not isinstance(row, dict):
                    raise ValueError(f"{key} entries must be objects")
                records.append({**row, "kind": row.get("kind", _KIND_FROM_KEY[key])})
        return "amep", records
    if "observations" in document:
        rows = document["observations"]
        if not isinstance(rows, list):
            raise ValueError("observations must be a list")
        return "wex", rows
    if "receipts" in document:
        rows = document["receipts"]
        if not isinstance(rows, list):
            raise ValueError("receipts must be a list")
        return "wex", rows
    if "items" in document:
        rows = document["items"]
        if not isinstance(rows, list):
            raise ValueError("items must be a list")
        return "generic", rows
    raise ValueError(
        "unrecognized receipt document; expected items, records, an AMEP packet, "
        "or WEX observations/receipts"
    )


def _classify_rows(rows: list[Any]) -> str:
    if not rows or not isinstance(rows[0], dict):
        return "generic"
    sample = rows[0]
    if "kind" in sample:
        return "amep"
    if any(key in sample for key in ("controllerGroupId", "provenanceRootId", "nodeId")):
        return "wex"
    return "generic"


def load_document(document: Any) -> Report:
    """Normalize a JSON document and collapse it. The `expect` member is ignored."""

    kind, rows = _rows_of(document)
    grant_rows: int | None = None
    distinct: int | None = None
    if kind == "amep":
        receipts, grant_rows, distinct = _amep_receipts(rows)
    elif kind == "wex":
        receipts = _wex_receipts(rows)
    else:
        receipts = []
        for row in rows:
            if not isinstance(row, dict):
                raise ValueError("receipts must be objects")
            receipts.append(_generic_receipt(row))
    return collapse(receipts, grant_table_rows=grant_rows, distinct_grant_pairs=distinct)


def collapse_path(path: Path) -> Report:
    document = json.loads(path.read_text(encoding="utf-8"))
    return load_document(document)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Report how many independent roots remain after copy-collapse.",
    )
    parser.add_argument(
        "paths",
        nargs="+",
        type=Path,
        help="JSON receipt files (generic items, an AMEP packet, or WEX observations)",
    )
    args = parser.parse_args(argv)
    for index, path in enumerate(args.paths):
        if len(args.paths) > 1:
            if index:
                print()
            print(f"file: {path}")
        try:
            report = collapse_path(path)
        except (OSError, json.JSONDecodeError, CycleError, ValueError) as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1
        sys.stdout.write(format_report(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
