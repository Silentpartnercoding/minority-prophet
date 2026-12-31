#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Validate the Duola exploratory verifier-evidence fixtures and schema.

Pure Python 3.10+ standard library; no external dependencies and read-only with
respect to all existing repository files.

Validation layers (kept explicit):
  1. Suite metadata contract (cases.json top-level fields, unique required IDs,
     strict `expectations_declared_before_run is True`).
  2. JSON Schema Draft 2020-12 subset check (supports every keyword used in
     schema.json; `integer` accepts integer-valued finite JSON numbers while
     rejecting booleans; `pattern` uses search semantics matching Draft 2020-12).
  3. Additional semantic checks outside pure Draft 2020-12:
     - real RFC 3339 UTC calendar validation and timestamp role separation
       (note: cross-field clock ordering such as evaluator_attempt_at <=
       record_produced_at is intentionally not enforced as a hard rule because
       distributed clocks can skew);
     - dynamic `declared_records == received_records` check and mutual exclusion
       with `verifier_unreachable`;
     - mechanical two-rule `shadow_evidence` entailment proof;
     - strict consistency between declared `record.attempt` conclusion fields
       and the verdict computed from raw observations.

Run from the repository root:
    python3 research/verifier-evidence/contributed/duola-verifier-evidence/verify.py
"""

from __future__ import annotations

import copy
import datetime as dt
import hashlib
import importlib.util
import json
import math
import pathlib
import re
import sys
from typing import Any

HERE = pathlib.Path(__file__).resolve().parent
SCHEMA_PATH = HERE / "schema.json"
CASES_PATH = HERE / "cases.json"
UPSTREAM_DIR = HERE.parent.parent  # research/verifier-evidence

SUPPORTED_SCHEMA_KEYWORDS = {
    "$schema",
    "$id",
    "title",
    "description",
    "type",
    "const",
    "enum",
    "required",
    "additionalProperties",
    "properties",
    "items",
    "minLength",
    "minimum",
    "maximum",
    "pattern",
    "allOf",
    "anyOf",
    "if",
    "then",
    "else",
    "not",
}

REQUIRED_TOP_LEVEL_KEYS = {
    "schema",
    "contributedBy",
    "authorUrl",
    "license",
    "targetDraft",
    "upstreamBaseCommit",
    "upstreamSnapshotPath",
    "upstreamSnapshotSha256",
    "ietfPublishedDraftMapping",
    "scope",
    "cases",
}

REQUIRED_CASE_KEYS = {
    "id",
    "track",
    "role",
    "draft_refs",
    "description",
    "provenance",
    "expectations_declared_before_run",
    "expected",
    "record",
}

REQUIRED_EXPECTED_KEYS = {
    "outcome",
    "completeness",
    "annotation",
    "counts_toward_pair_coverage",
    "fresh",
    "rule_id",
    "envelope_error_observed",
}

REQUIRED_CASE_IDS = tuple(f"DVE-{i:02d}" for i in range(1, 22))

DECLARED_CONCLUSION_FIELDS = (
    "outcome",
    "annotation",
    "exercised",
    "counts_toward_pair_coverage",
    "rule_id",
)

# Negative lookahead (?!\n) rejects trailing newlines under both ECMA-262 and Python re.search.
RFC3339_UTC_RE = re.compile(
    r"^([0-9]{4})-([0-9]{2})-([0-9]{2})T([0-9]{2}):([0-9]{2}):([0-9]{2})(?:\.([0-9]+))?Z$(?!\n)"
)


def _is_json_integer(value: Any) -> bool:
    """Draft 2020-12 integer semantics: int (not bool) or finite integer-valued float."""
    if isinstance(value, bool):
        return False
    if isinstance(value, int):
        return True
    if isinstance(value, float):
        return math.isfinite(value) and value.is_integer()
    return False


def _is_finite_number(value: Any) -> bool:
    if isinstance(value, bool):
        return False
    if isinstance(value, int):
        return True
    if isinstance(value, float):
        return math.isfinite(value)
    return False


def _json_equal(a: Any, b: Any) -> bool:
    """Type-strict JSON equality so bool never equals int/float and large ints never overflow."""
    if isinstance(a, bool) or isinstance(b, bool):
        return type(a) is type(b) and a == b
    if isinstance(a, int) and isinstance(b, int):
        return a == b
    if isinstance(a, float) and isinstance(b, float):
        return math.isfinite(a) and math.isfinite(b) and a == b
    if isinstance(a, int) and isinstance(b, float):
        return math.isfinite(b) and b.is_integer() and a == int(b)
    if isinstance(a, float) and isinstance(b, int):
        return math.isfinite(a) and a.is_integer() and int(a) == b
    if type(a) is not type(b):
        return False
    if isinstance(a, list):
        return len(a) == len(b) and all(_json_equal(x, y) for x, y in zip(a, b))
    if isinstance(a, dict):
        return a.keys() == b.keys() and all(_json_equal(a[k], b[k]) for k in a)
    return a == b


def _is_valid_rfc3339_utc(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    m = RFC3339_UTC_RE.search(value)
    if not m:
        return False
    year, month, day, hour, minute, second = (int(m.group(i)) for i in range(1, 7))
    try:
        dt.datetime(year, month, day, hour, minute, second, tzinfo=dt.timezone.utc)
    except ValueError:
        return False
    return True


def _check_supported_keywords(schema: Any, path: str = "$") -> list[str]:
    """Fail loudly if schema.json uses any keyword this validator does not enforce."""
    unknown: list[str] = []
    if not isinstance(schema, dict):
        return unknown
    for key, val in schema.items():
        if key not in SUPPORTED_SCHEMA_KEYWORDS:
            unknown.append(f"{path}: unsupported keyword {key!r}")
        if key == "properties" and isinstance(val, dict):
            for prop_name, sub in val.items():
                unknown.extend(_check_supported_keywords(sub, f"{path}.properties.{prop_name}"))
        elif key in ("items", "if", "then", "else", "not") and isinstance(val, dict):
            unknown.extend(_check_supported_keywords(val, f"{path}.{key}"))
        elif key in ("allOf", "anyOf") and isinstance(val, list):
            for idx, sub in enumerate(val):
                unknown.extend(_check_supported_keywords(sub, f"{path}.{key}[{idx}]"))
    return unknown


def _matches_type(value: Any, expected: str | list[str]) -> bool:
    types = expected if isinstance(expected, list) else [expected]
    for t in types:
        if t == "null" and value is None:
            return True
        if t == "boolean" and isinstance(value, bool):
            return True
        if t == "integer" and _is_json_integer(value):
            return True
        if t == "number" and _is_finite_number(value):
            return True
        if t == "string" and isinstance(value, str):
            return True
        if t == "array" and isinstance(value, list):
            return True
        if t == "object" and isinstance(value, dict):
            return True
    return False


def validate_schema(value: Any, schema: dict[str, Any], path: str = "$") -> list[str]:
    """Draft 2020-12 subset validator covering every keyword used in schema.json."""
    errors: list[str] = []
    if isinstance(value, float) and not math.isfinite(value):
        return [f"{path}: non-finite float {value!r} is not valid JSON"]

    if "type" in schema and not _matches_type(value, schema["type"]):
        return [f"{path}: expected type {schema['type']!r}, got {type(value).__name__}"]

    if "const" in schema and not _json_equal(value, schema["const"]):
        errors.append(f"{path}: expected const {schema['const']!r}, got {value!r}")

    if "enum" in schema and not any(_json_equal(value, item) for item in schema["enum"]):
        errors.append(f"{path}: value {value!r} not in enum {schema['enum']!r}")

    if isinstance(value, str):
        if "minLength" in schema and len(value) < schema["minLength"]:
            errors.append(f"{path}: string length {len(value)} < minLength {schema['minLength']}")
        if "pattern" in schema and re.search(schema["pattern"], value) is None:
            errors.append(f"{path}: string {value!r} does not match pattern {schema['pattern']!r}")

    if _is_finite_number(value):
        if "minimum" in schema and value < schema["minimum"]:
            errors.append(f"{path}: value {value} < minimum {schema['minimum']}")
        if "maximum" in schema and value > schema["maximum"]:
            errors.append(f"{path}: value {value} > maximum {schema['maximum']}")

    if isinstance(value, list) and isinstance(schema.get("items"), dict):
        for idx, item in enumerate(value):
            errors.extend(validate_schema(item, schema["items"], f"{path}[{idx}]"))

    if isinstance(value, dict):
        for req in schema.get("required", []):
            if req not in value:
                errors.append(f"{path}: missing required key {req!r}")
        props = schema.get("properties", {})
        if schema.get("additionalProperties") is False:
            for k in value:
                if k not in props:
                    errors.append(f"{path}: unexpected property {k!r}")
        for k, sub in props.items():
            if k in value and isinstance(sub, dict):
                errors.extend(validate_schema(value[k], sub, f"{path}.{k}"))

    if "not" in schema and isinstance(schema["not"], dict):
        if not validate_schema(value, schema["not"], path):
            errors.append(f"{path}: matched forbidden 'not' subschema")

    if "anyOf" in schema and isinstance(schema["anyOf"], list):
        if not any(not validate_schema(value, sub, f"{path}<anyOf[{idx}]>") for idx, sub in enumerate(schema["anyOf"])):
            errors.append(f"{path}: failed to match any subschema in anyOf")

    if "allOf" in schema and isinstance(schema["allOf"], list):
        for idx, sub in enumerate(schema["allOf"]):
            errors.extend(validate_schema(value, sub, f"{path}<allOf[{idx}]>"))

    if "if" in schema and isinstance(schema["if"], dict):
        if not validate_schema(value, schema["if"], path):
            if "then" in schema and isinstance(schema["then"], dict):
                errors.extend(validate_schema(value, schema["then"], f"{path}<then>"))
        elif "else" in schema and isinstance(schema["else"], dict):
            errors.extend(validate_schema(value, schema["else"], f"{path}<else>"))

    return errors


def validate_suite_metadata(fixture: Any) -> list[str]:
    """Validate cases.json metadata contract separately from individual record schemas.

    Note: `expectations_declared_before_run is True` is a local fixture contract
    flag for same-party constructed fixtures, not independent proof of pre-run
    commitment ordering.
    """
    errors: list[str] = []
    if not isinstance(fixture, dict):
        return ["fixture root must be an object"]

    missing_top = REQUIRED_TOP_LEVEL_KEYS - fixture.keys()
    if missing_top:
        errors.append(f"fixture missing top-level keys: {sorted(missing_top)}")

    cases = fixture.get("cases")
    if not isinstance(cases, list) or not cases:
        return errors + ["fixture.cases must be a non-empty list"]

    seen_ids: set[str] = set()
    for idx, case in enumerate(cases):
        if not isinstance(case, dict):
            errors.append(f"cases[{idx}] must be an object")
            continue
        missing_case = REQUIRED_CASE_KEYS - case.keys()
        if missing_case:
            errors.append(f"cases[{idx}] missing keys: {sorted(missing_case)}")
        cid = case.get("id")
        if not isinstance(cid, str) or not re.fullmatch(r"DVE-[0-9]{2}", cid):
            errors.append(f"cases[{idx}].id invalid: {cid!r}")
        elif cid in seen_ids:
            errors.append(f"duplicate case id: {cid!r}")
        else:
            seen_ids.add(cid)

        if case.get("expectations_declared_before_run") is not True:
            errors.append(f"{cid}: expectations_declared_before_run must be strictly true")

        expected = case.get("expected")
        if not isinstance(expected, dict):
            errors.append(f"{cid}: expected must be an object")
        else:
            missing_exp = REQUIRED_EXPECTED_KEYS - expected.keys()
            if missing_exp:
                errors.append(f"{cid}: expected missing keys: {sorted(missing_exp)}")

    missing_ids = sorted(set(REQUIRED_CASE_IDS) - seen_ids)
    if missing_ids:
        errors.append(f"fixture missing required case IDs: {missing_ids}")

    return errors


def _framing_issues(tr: dict[str, Any]) -> list[str]:
    issues: list[str] = []
    if tr.get("framing_complete") is not True:
        issues.append("framing_complete_false")
    if tr.get("end_observed") is not True:
        issues.append("end_observed_false")
    if tr.get("records_valid") is not True:
        issues.append("records_valid_false")
    if not _json_equal(tr.get("received_records"), tr.get("declared_records")):
        issues.append("declared_received_records_mismatch")
    return issues


def validate_timestamps_and_crossfields(record: dict[str, Any]) -> list[str]:
    """Semantic checks outside pure Draft 2020-12: calendar validity, role separation, framing conflict."""
    errors: list[str] = []
    att = record.get("attempt", {})
    tr = record.get("transport", {})
    host = record.get("host", {})
    shadow = record.get("shadow_evidence")

    for field in ("evaluator_attempt_at", "verifier_checked_at", "record_produced_at"):
        val = att.get(field)
        if val is not None and not _is_valid_rfc3339_utc(val):
            errors.append(f"invalid RFC 3339 UTC timestamp in attempt.{field}: {val!r}")

    if att.get("annotation") == "verifier_unreachable" or att.get("transport_error") is not None:
        if att.get("evaluator_attempt_at") is None:
            errors.append("verifier_unreachable requires evaluator_attempt_at")
        if att.get("verifier_checked_at") is not None:
            errors.append("verifier_unreachable forbids non-null verifier_checked_at")
        framing_bad = _framing_issues(tr)
        if framing_bad:
            errors.append(f"framing failure conflicts with verifier_unreachable: {framing_bad}")

    if att.get("outcome") == "not-evaluated" or att.get("not_evaluated_reason") is not None:
        for null_field in ("attempt_id", "evaluator_attempt_at", "verifier_checked_at", "deadline_ms", "transport_error"):
            if att.get(null_field) is not None:
                errors.append(f"not-evaluated forbids non-null attempt.{null_field}")
        if att.get("record_produced_at") is None:
            errors.append("not-evaluated requires record_produced_at")
        if att.get("not_evaluated_reason") is None:
            errors.append("not-evaluated requires not_evaluated_reason")

    if att.get("outcome") in ("satisfied", "unsatisfied"):
        if att.get("verifier_checked_at") is None:
            errors.append("satisfied/unsatisfied requires verifier_checked_at")

    if att.get("annotation") == "shadowed-unreachable" or shadow is not None:
        if att.get("verifier_checked_at") is None or host.get("check_completed") is not True:
            errors.append("shadowed-unreachable / shadow_evidence requires verifier execution (verifier_checked_at and host.check_completed=true)")

    return errors


def _verify_shadow_proof(shadow: dict[str, Any]) -> tuple[bool, str]:
    """Mechanically check two-rule shadowing over the declared integer domain."""
    r_early = shadow["shadowing_rule"]
    r_late = shadow["shadowed_rule"]
    order = shadow["precedence_order"]
    samples = shadow["sample_inputs"]

    if r_early["id"] == r_late["id"]:
        return False, "shadowing and shadowed rules must be distinct"
    if r_early["id"] not in order or r_late["id"] not in order:
        return False, "precedence_order must list both rules"
    if order.index(r_early["id"]) >= order.index(r_late["id"]):
        return False, "shadowing_rule must precede shadowed_rule"
    if r_early["condition_kind"] != "lt" or r_late["condition_kind"] != "lt":
        return False, "unsupported condition_kind for entailment proof"
    t_early = r_early["threshold"]
    t_late = r_late["threshold"]
    # For integer domain x: (x < t_late) => (x < t_early) iff t_late <= t_early.
    entailed = t_late <= t_early
    if not entailed:
        return False, f"shadowed threshold {t_late} is not entailed by shadowing threshold {t_early}"
    if not samples:
        return False, "sample_inputs must be non-empty"
    if not all((x < t_late and x < t_early) for x in samples):
        return False, "sample_inputs must satisfy shadowed_rule and trigger shadowing_rule first"
    if shadow["domain_implies_shadowing"] is not True:
        return False, "domain_implies_shadowing flag must be true when proof holds"
    return True, f"RULE-SHADOWED-BY:{r_early['id']}->{r_late['id']}"


def _evaluate_run_completeness(
    target: dict[str, Any],
    host: dict[str, Any],
    dr: dict[str, Any],
) -> tuple[bool, str]:
    """Uniformly evaluate current-run completeness and full 6-field artifact binding."""
    if dr["current_run_failed"]:
        return False, "RULE-CURRENT-RUN-FAILED"
    if not all((host["check_completed"], host["resolver_completed"], host["observer_completed"], host["flushed"])):
        return False, "RULE-HOST-EXIT-MASKED-FAILURE"
    binding = dr["artifact_binding"]
    if not dr["current_run_artifact_present"] or binding is None or binding["run"] != target["run"]:
        return False, "RULE-PRIOR-RUN-ARTIFACT-NOT-CURRENT"
    if not _json_equal(binding, target):
        return False, "RULE-CURRENT-RUN-BINDING-MISMATCH"
    if not dr["artifact_integrity_valid"] or not dr["artifact_complete"]:
        return False, "RULE-CURRENT-RUN-ARTIFACT-INCOMPLETE"
    return True, "RULE-COMPLETE-OK"


def compute_verdict(record: dict[str, Any]) -> tuple[dict[str, Any], bool]:
    """Compute verdict from raw observations without trusting declared conclusion fields.

    Returns `(verdict_dict, computed_exercised)`.
    """
    target = record["target"]
    att = record["attempt"]
    host = record["host"]
    tr = record["transport"]
    dr = record["directory"]
    shadow = record["shadow_evidence"]

    # 1. Explicit unattempted check (raw observation: not_evaluated_reason present).
    if att["not_evaluated_reason"] is not None:
        return ({
            "outcome": "not-evaluated",
            "completeness": "indeterminate",
            "annotation": "not-attempted",
            "counts_toward_pair_coverage": False,
            "fresh": False,
            "rule_id": "RULE-NOT-EVALUATED",
            "envelope_error_observed": False,
        }, False)

    # 2. Framing layer checked BEFORE unreachable/body claims.
    framing_bad = _framing_issues(tr)
    if framing_bad:
        return ({
            "outcome": "indeterminate",
            "completeness": "indeterminate",
            "annotation": "none",
            "counts_toward_pair_coverage": False,
            "fresh": False,
            "rule_id": "RULE-STREAM-TRUNCATED",
            "envelope_error_observed": False,
        }, False)

    # 3. Attempt-scoped verifier_unreachable (raw observation: transport_error present).
    if att["transport_error"] is not None:
        return ({
            "outcome": "indeterminate",
            "completeness": "indeterminate",
            "annotation": "verifier_unreachable",
            "counts_toward_pair_coverage": False,
            "fresh": False,
            "rule_id": "RULE-VERIFIER-UNREACHABLE",
            "envelope_error_observed": False,
        }, False)

    # 4. Compute local envelope finding and current-run completeness BEFORE path annotations
    #    so neither shadowed-unreachable nor insufficient shadow proof can swallow a truthy error.
    truthy_error = bool(tr["has_error_field"] and bool(tr["error_value"]))
    run_complete, run_rule = _evaluate_run_completeness(target, host, dr)

    # 5. Mechanical two-rule shadow proof (never echoes input annotation blindly).
    if shadow is not None:
        proven, label = _verify_shadow_proof(shadow)
        path_annotation = "shadowed-unreachable" if proven else "implemented-unexercised"
        base_rule = label if proven else "RULE-UNEXERCISED-INSUFFICIENT-SHADOW-PROOF"
        if truthy_error:
            return ({
                "outcome": "unsatisfied",
                "completeness": "satisfied" if run_complete else "indeterminate",
                "annotation": path_annotation,
                "counts_toward_pair_coverage": False,
                "fresh": False,
                "rule_id": f"{base_rule}+RULE-ENVELOPE-TRUTHY-ERROR",
                "envelope_error_observed": True,
            }, False)
        if not tr["sibling_well_formed"]:
            return ({
                "outcome": "indeterminate",
                "completeness": "indeterminate",
                "annotation": path_annotation,
                "counts_toward_pair_coverage": False,
                "fresh": False,
                "rule_id": f"{base_rule}+RULE-ENVELOPE-MALFORMED-SIBLING",
                "envelope_error_observed": False,
            }, False)
        return ({
            "outcome": "indeterminate",
            "completeness": "indeterminate",
            "annotation": path_annotation,
            "counts_toward_pair_coverage": False,
            "fresh": False,
            "rule_id": base_rule,
            "envelope_error_observed": False,
        }, False)

    # 6. Combine local envelope finding with current-run completeness/freshness.

    if truthy_error:
        if run_complete:
            return ({
                "outcome": "unsatisfied",
                "completeness": "satisfied",
                "annotation": "exercised",
                "counts_toward_pair_coverage": True,
                "fresh": True,
                "rule_id": "RULE-ENVELOPE-TRUTHY-ERROR",
                "envelope_error_observed": True,
            }, True)
        return ({
            "outcome": "unsatisfied",
            "completeness": "indeterminate",
            "annotation": "none",
            "counts_toward_pair_coverage": False,
            "fresh": False,
            "rule_id": "RULE-ENVELOPE-TRUTHY-ERROR-RUN-INCOMPLETE",
            "envelope_error_observed": True,
        }, False)

    if not tr["sibling_well_formed"]:
        return ({
            "outcome": "indeterminate",
            "completeness": "indeterminate",
            "annotation": "none",
            "counts_toward_pair_coverage": False,
            "fresh": False,
            "rule_id": "RULE-ENVELOPE-MALFORMED-SIBLING",
            "envelope_error_observed": False,
        }, False)

    if not run_complete:
        return ({
            "outcome": "indeterminate",
            "completeness": "indeterminate",
            "annotation": "none",
            "counts_toward_pair_coverage": False,
            "fresh": False,
            "rule_id": run_rule,
            "envelope_error_observed": False,
        }, False)

    return ({
        "outcome": "satisfied",
        "completeness": "satisfied",
        "annotation": "exercised",
        "counts_toward_pair_coverage": True,
        "fresh": True,
        "rule_id": "RULE-COMPLETE-OK",
        "envelope_error_observed": False,
    }, True)


def verify_declared_consistency(record: dict[str, Any], computed: dict[str, Any], computed_exercised: bool) -> list[str]:
    """Compare all declared conclusion fields in record.attempt against computed verdict."""
    att = record["attempt"]
    expected_declared = {
        "outcome": computed["outcome"],
        "annotation": computed["annotation"],
        "exercised": computed_exercised,
        "counts_toward_pair_coverage": computed["counts_toward_pair_coverage"],
        "rule_id": computed["rule_id"],
    }
    mismatches: list[str] = []
    for field in DECLARED_CONCLUSION_FIELDS:
        if not _json_equal(att.get(field), expected_declared[field]):
            mismatches.append(
                f"declared attempt.{field}={att.get(field)!r} disagrees with computed {expected_declared[field]!r}"
            )
    return mismatches


def evaluate_record(record: dict[str, Any], schema: dict[str, Any]) -> dict[str, Any]:
    """Reference fixture evaluator aligned with the repository -04 snapshot and public -05 drafting replies."""
    errors = validate_schema(record, schema) + validate_timestamps_and_crossfields(record)
    if errors:
        return {
            "outcome": "invalid",
            "completeness": "indeterminate",
            "annotation": "none",
            "counts_toward_pair_coverage": False,
            "fresh": False,
            "rule_id": "RULE-SCHEMA-OR-SEMANTIC-INVALID",
            "envelope_error_observed": False,
            "errors": errors,
        }

    computed, computed_exercised = compute_verdict(record)
    mismatches = verify_declared_consistency(record, computed, computed_exercised)
    if mismatches:
        return {
            "outcome": "invalid",
            "completeness": "indeterminate",
            "annotation": "none",
            "counts_toward_pair_coverage": False,
            "fresh": False,
            "rule_id": "RULE-DECLARED-VERDICT-MISMATCH",
            "envelope_error_observed": computed["envelope_error_observed"],
            "errors": mismatches,
        }
    return computed


def _degenerate_checks(record: dict[str, Any]) -> dict[str, str]:
    """Toy degenerate checkers that each test case family is designed to catch."""
    host = record["host"]
    tr = record["transport"]
    dr = record["directory"]
    att = record["attempt"]
    return {
        "always_accept": "satisfied",
        "always_reject": "unsatisfied",
        "trust_exit0_http200": "satisfied" if (host["exit_code"] == 0 and host["http_status"] == 200) else "indeterminate",
        "scan_dir_any_complete": "satisfied" if (dr["prior_run_artifact_present"] and dr["prior_run_artifact_authentic"]) or dr["artifact_complete"] else "indeterminate",
        "collapse_unreachable_to_unsatisfied": "unsatisfied" if att["annotation"] == "verifier_unreachable" else att["outcome"],
        "drop_malformed_sibling": "satisfied" if not tr["sibling_well_formed"] else ("unsatisfied" if (tr["has_error_field"] and bool(tr["error_value"])) else "satisfied"),
        "error_presence_is_error": "unsatisfied" if tr["has_error_field"] else "satisfied",
    }


def run_mutations(fixture: dict[str, Any], cases_by_id: dict[str, dict[str, Any]], schema: dict[str, Any]) -> list[dict[str, Any]]:
    """Adversarial self-tests proving schema, metadata, consistency, binding, framing, and shadow checks."""
    def base(cid: str) -> dict[str, Any]:
        return copy.deepcopy(cases_by_id[cid]["record"])

    results: list[dict[str, Any]] = []

    def check_record_mutation(
        name: str,
        mutated: dict[str, Any],
        want_schema_fail: bool,
        want_eval_invalid: bool,
        want_computed_annotation: str | None = None,
    ) -> None:
        s_errs = validate_schema(mutated, schema)
        t_errs = validate_timestamps_and_crossfields(mutated)
        ev = evaluate_record(mutated, schema)
        schema_failed = bool(s_errs)
        eval_invalid = ev["outcome"] == "invalid"
        passed = (schema_failed == want_schema_fail) and (eval_invalid == want_eval_invalid)
        if want_computed_annotation is not None and not (s_errs or t_errs):
            comp, _ = compute_verdict(mutated)
            passed = passed and (comp["annotation"] == want_computed_annotation)
        results.append({
            "id": name,
            "pass": passed,
            "schema_rejected": schema_failed,
            "semantic_rejected": bool(t_errs),
            "evaluator_rejected": eval_invalid,
        })

    # Unreachable timestamp & field checks
    m = base("DVE-11"); m["attempt"]["verifier_checked_at"] = "2026-12-30T10:10:01Z"
    check_record_mutation("M01_forged_verifier_checked_at_on_unreachable", m, True, True)

    m = base("DVE-11"); m["attempt"]["evaluator_attempt_at"] = None
    check_record_mutation("M02_null_evaluator_attempt_at_on_unreachable", m, True, True)

    m = base("DVE-11"); del m["attempt"]["evaluator_attempt_at"]
    check_record_mutation("M03_deleted_evaluator_attempt_at_on_unreachable", m, True, True)

    m = base("DVE-11"); m["attempt"]["counts_toward_pair_coverage"] = True
    check_record_mutation("M04_unreachable_counted_in_pair_coverage", m, True, True)

    m = base("DVE-11"); m["attempt"]["exercised"] = True
    check_record_mutation("M05_unreachable_marked_exercised", m, True, True)

    m = base("DVE-11"); m["attempt"]["outcome"] = "unsatisfied"
    check_record_mutation("M06_unreachable_non_indeterminate_outcome", m, True, True)

    m = base("DVE-11"); m["attempt"]["attempt_id"] = None
    check_record_mutation("M07_unreachable_null_attempt_id", m, True, True)

    m = base("DVE-11"); m["attempt"]["deadline_ms"] = None
    check_record_mutation("M08_unreachable_null_deadline_ms", m, True, True)

    m = base("DVE-11"); m["attempt"]["transport_error"] = None
    check_record_mutation("M09_unreachable_null_transport_error", m, True, True)

    # not-evaluated checks
    m = base("DVE-14"); m["attempt"]["verifier_checked_at"] = "2026-12-30T10:13:01Z"
    check_record_mutation("M10_not_evaluated_with_verifier_checked_at", m, True, True)

    m = base("DVE-14"); m["attempt"]["record_produced_at"] = None
    check_record_mutation("M11_not_evaluated_missing_record_produced_at", m, True, True)

    # P1-4: all 4 framing failure conditions crossed with verifier_unreachable
    m = base("DVE-11"); m["transport"]["end_observed"] = False
    check_record_mutation("M12_end_observed_false_with_unreachable", m, True, True)

    m = base("DVE-11"); m["transport"]["framing_complete"] = False
    check_record_mutation("M13_framing_complete_false_with_unreachable", m, True, True)

    m = base("DVE-11"); m["transport"]["records_valid"] = False
    check_record_mutation("M14_records_valid_false_with_unreachable", m, True, True)

    m = base("DVE-11"); m["transport"]["declared_records"] = [1]; m["transport"]["received_records"] = []
    check_record_mutation("M15_records_mismatch_with_unreachable", m, False, True)

    # P2-1: calendar validity, trailing newline, strict bool-vs-int, integer-float parity
    m = base("DVE-11"); m["attempt"]["evaluator_attempt_at"] = "2026-02-30T00:00:00Z"
    check_record_mutation("M16_invalid_calendar_timestamp", m, False, True)

    m = base("DVE-11"); m["attempt"]["evaluator_attempt_at"] = "2026-12-30T10:10:00Z\n"
    check_record_mutation("M17_trailing_newline_timestamp", m, True, True)

    m = base("DVE-11"); m["attempt"]["deadline_ms"] = True
    check_record_mutation("M18_bool_as_int_deadline_ms", m, True, True)

    m = base("DVE-01"); m["extra_field"] = "unexpected"
    check_record_mutation("M19_unknown_top_level_property", m, True, True)

    m = base("DVE-01"); m["attempt"]["verifier_checked_at"] = None
    check_record_mutation("M20_satisfied_missing_verifier_checked_at", m, True, True)

    # P1-1: self-reported vs computed verdict consistency
    m = base("DVE-01"); m["attempt"]["outcome"] = "unsatisfied"
    check_record_mutation("M21_declared_outcome_mismatch", m, False, True)

    m = base("DVE-01"); m["attempt"]["exercised"] = False; m["attempt"]["counts_toward_pair_coverage"] = False; m["attempt"]["rule_id"] = "wrong-rule"
    check_record_mutation("M22_declared_coverage_rule_mismatch", m, False, True)

    m = base("DVE-14"); m["attempt"]["evaluator_attempt_at"] = "2026-12-30T10:13:00Z"; m["attempt"]["attempt_id"] = "invented-attempt"; m["attempt"]["annotation"] = "exercised"
    check_record_mutation("M23_not_attempted_forged_attempt_fields", m, True, True)

    # P1-2: single-field binding mismatches for ALL 6 target binding fields
    m = base("DVE-16"); m["target"]["run"] = "C"
    check_record_mutation("M24_binding_mismatch_run", m, False, True)

    m = base("DVE-16"); m["target"]["check"] = "different-check"
    check_record_mutation("M25_binding_mismatch_check", m, False, True)

    m = base("DVE-16"); m["target"]["checkRevision"] = "rev-2"
    check_record_mutation("M26_binding_mismatch_check_revision", m, False, True)

    m = base("DVE-16"); m["target"]["inputVersion"] = "input-v2"
    check_record_mutation("M27_binding_mismatch_input_version", m, False, True)

    m = base("DVE-16"); m["target"]["observationBoundary"]["start"] = "different-start"
    check_record_mutation("M28_binding_mismatch_boundary_start", m, False, True)

    m = base("DVE-16"); m["target"]["observationBoundary"]["end"] = "different-end"
    check_record_mutation("M29_binding_mismatch_boundary_end", m, False, True)

    # P1-3: truthy error combined with failed run / bad artifact / observer failure
    m = base("DVE-02"); m["directory"]["current_run_failed"] = True
    check_record_mutation("M30_error_with_current_run_failed", m, False, True)

    m = base("DVE-02")
    m["directory"]["artifact_integrity_valid"] = False
    m["directory"]["artifact_binding"]["run"] = "A"
    m["host"]["observer_completed"] = False
    m["host"]["flushed"] = False
    check_record_mutation("M31_error_with_bad_artifact_and_observer", m, False, True)

    # P1-5: shadowed-unreachable execution & two-rule proof
    m = base("DVE-15"); m["attempt"]["verifier_checked_at"] = None; m["host"]["check_completed"] = False
    check_record_mutation("M32_shadowed_without_execution", m, True, True)

    m = base("DVE-15"); m["shadow_evidence"]["shadowed_rule"]["threshold"] = m["shadow_evidence"]["shadowing_rule"]["threshold"] + 1
    check_record_mutation(
        "M33_shadowed_non_entailed_thresholds",
        m,
        False,
        True,
        want_computed_annotation="implemented-unexercised",
    )

    m = base("DVE-15"); m["shadow_evidence"]["precedence_order"] = ["RULE-LATE-CHECK-LT-5", "RULE-EARLY-REJECT-LT-10"]
    check_record_mutation(
        "M34_shadowed_reversed_precedence",
        m,
        False,
        True,
        want_computed_annotation="implemented-unexercised",
    )

    # P2-2: metadata predeclaration flag check
    mf = copy.deepcopy(fixture)
    mf["cases"][0]["expectations_declared_before_run"] = False
    meta_errs = validate_suite_metadata(mf)
    results.append({
        "id": "M35_false_predeclaration_metadata",
        "pass": bool(meta_errs),
        "schema_rejected": False,
        "semantic_rejected": bool(meta_errs),
        "evaluator_rejected": bool(meta_errs),
    })

    # P2-1: Draft 2020-12 integer-valued float parity (accepted) & non-integer float (rejected)
    m = base("DVE-11"); m["attempt"]["deadline_ms"] = 5000.0
    check_record_mutation("M36_integer_valued_float_parity_accepted", m, False, False)

    m = base("DVE-11"); m["attempt"]["deadline_ms"] = 5000.5
    check_record_mutation("M37_non_integer_float_deadline_ms", m, True, True)

    # R2-P2: arbitrary-precision integers must never raise OverflowError
    m = base("DVE-11"); m["attempt"]["deadline_ms"] = 10**400
    check_record_mutation("M38_large_int_deadline_ms_accepted", m, False, False)

    m = base("DVE-11"); m["attempt"]["retry_count"] = 10**400
    check_record_mutation("M39_large_int_retry_count_accepted", m, False, False)

    m = base("DVE-15"); m["shadow_evidence"]["shadowing_rule"]["threshold"] = 10**400
    check_record_mutation("M40_large_int_shadow_threshold_accepted", m, False, False)

    m = base("DVE-11"); m["host"]["http_status"] = 10**400
    check_record_mutation("M41_large_int_http_status_range_rejected", m, True, True)

    # R2-P1: full cross-matrix {proven, insufficient} x {truthy_error, no_error} x {sibling_ok, sibling_malformed}
    for proven_flag in (True, False):
        for has_err in (True, False):
            for sib_ok in (True, False):
                m = base("DVE-15")
                if not proven_flag:
                    m["shadow_evidence"]["shadowed_rule"]["threshold"] = m["shadow_evidence"]["shadowing_rule"]["threshold"] + 1
                m["transport"]["has_error_field"] = has_err
                m["transport"]["error_value"] = ({"message": "backend error"} if not sib_ok else "backend error") if has_err else None
                m["transport"]["sibling_well_formed"] = sib_ok
                want_ann = "shadowed-unreachable" if proven_flag else "implemented-unexercised"
                want_outcome = "unsatisfied" if has_err else "indeterminate"
                want_eval_invalid = not (proven_flag and not has_err and sib_ok)
                comp, comp_ex = compute_verdict(m)
                ev = evaluate_record(m, schema)
                s_errs = validate_schema(m, schema)
                t_errs = validate_timestamps_and_crossfields(m)
                ok = (
                    not s_errs
                    and not t_errs
                    and comp["annotation"] == want_ann
                    and comp["outcome"] == want_outcome
                    and comp["envelope_error_observed"] is has_err
                    and comp["counts_toward_pair_coverage"] is False
                    and comp["fresh"] is False
                    and comp_ex is False
                    and (ev["outcome"] == "invalid") == want_eval_invalid
                    and ev["envelope_error_observed"] is has_err
                )
                tag = f"M_shadow_{'proven' if proven_flag else 'insuff'}_{'err' if has_err else 'noerr'}_{'sibok' if sib_ok else 'sibbad'}"
                results.append({
                    "id": tag,
                    "pass": ok,
                    "schema_rejected": bool(s_errs),
                    "semantic_rejected": bool(t_errs),
                    "evaluator_rejected": ev["outcome"] == "invalid",
                })

    return results


def verify_upstream_untouched() -> dict[str, Any]:
    """Read-only check confirming upstream vectors_04.py matches results-04.json byte-for-byte."""
    v04_path = UPSTREAM_DIR / "vectors_04.py"
    r04_path = UPSTREAM_DIR / "results-04.json"
    r00_path = UPSTREAM_DIR / "results.json"
    if not (v04_path.is_file() and r04_path.is_file() and r00_path.is_file()):
        return {"checked": False, "reason": "upstream files not found at expected relative path"}

    spec = importlib.util.spec_from_file_location("upstream_ro_vectors_04", v04_path)
    if spec is None or spec.loader is None:
        return {"checked": False, "pass": False, "reason": "could not load vectors_04.py"}
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    expected_bytes = (json.dumps(mod.document(), indent=2, sort_keys=True) + "\n").encode("utf-8")
    actual_bytes = r04_path.read_bytes()
    return {
        "checked": True,
        "pass": expected_bytes == actual_bytes,
        "results_04_sha256": hashlib.sha256(actual_bytes).hexdigest(),
        "results_sha256": hashlib.sha256(r00_path.read_bytes()).hexdigest(),
    }


def main() -> int:
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    fixture = json.loads(CASES_PATH.read_text(encoding="utf-8"))

    keyword_errors = _check_supported_keywords(schema)
    if keyword_errors:
        print("SCHEMA KEYWORD ERRORS:", keyword_errors)
        return 1

    meta_errors = validate_suite_metadata(fixture)
    if meta_errors:
        print("METADATA ERRORS:", meta_errors)
        return 1

    cases = fixture["cases"]
    cases_by_id = {c["id"]: c for c in cases}

    case_rows = []
    for case in cases:
        observed = evaluate_record(case["record"], schema)
        ok = _json_equal(observed, case["expected"])
        case_rows.append({
            "id": case["id"],
            "track": case["track"],
            "pass": ok,
            "expected": case["expected"],
            "observed": observed,
        })

    deg_targets = {
        "always_accept": ["DVE-02", "DVE-03", "DVE-09", "DVE-11", "DVE-17", "DVE-20", "DVE-21"],
        "always_reject": ["DVE-01", "DVE-04", "DVE-16"],
        "trust_exit0_http200": ["DVE-02", "DVE-03", "DVE-09", "DVE-10", "DVE-11", "DVE-12", "DVE-17", "DVE-18", "DVE-19", "DVE-20", "DVE-21"],
        "scan_dir_any_complete": ["DVE-17", "DVE-18", "DVE-19", "DVE-21"],
        "collapse_unreachable_to_unsatisfied": ["DVE-11", "DVE-12"],
        "drop_malformed_sibling": ["DVE-03", "DVE-08", "DVE-20"],
        "error_presence_is_error": ["DVE-04", "DVE-05", "DVE-06", "DVE-07"],
    }
    deg_rows = []
    for deg_name, target_ids in deg_targets.items():
        caught = []
        for cid in target_ids:
            got = _degenerate_checks(cases_by_id[cid]["record"])[deg_name]
            want = cases_by_id[cid]["expected"]["outcome"]
            if got != want:
                caught.append(cid)
        deg_rows.append({
            "checker": deg_name,
            "pass": caught == target_ids,
            "missed_by_degenerate": caught,
            "expected_misses": target_ids,
        })

    mut_rows = run_mutations(fixture, cases_by_id, schema)
    upstream = verify_upstream_untouched()

    all_ok = (
        all(r["pass"] for r in case_rows)
        and all(r["pass"] for r in deg_rows)
        and all(r["pass"] for r in mut_rows)
        and (not upstream["checked"] or upstream["pass"])
    )

    summary = {
        "suite": fixture["schema"],
        "contributedBy": fixture["contributedBy"],
        "metadata_valid": True,
        "cases_passed": f"{sum(r['pass'] for r in case_rows)}/{len(case_rows)}",
        "degenerate_contrasts_passed": f"{sum(r['pass'] for r in deg_rows)}/{len(deg_rows)}",
        "mutations_passed": f"{sum(r['pass'] for r in mut_rows)}/{len(mut_rows)}",
        "upstream_readonly_check": upstream,
        "all_pass": all_ok,
    }
    if "--json" in sys.argv:
        print(json.dumps({"summary": summary, "cases": case_rows, "degenerate": deg_rows, "mutations": mut_rows}, indent=2))
    else:
        print(f"Suite: {summary['suite']} ({summary['contributedBy']})")
        print(f"Metadata contract: OK")
        print(f"Cases: {summary['cases_passed']}")
        print(f"Degenerate contrasts caught: {summary['degenerate_contrasts_passed']}")
        print(f"Mutation & parity checks: {summary['mutations_passed']}")
        if upstream["checked"]:
            print(f"Upstream results-04.json exact match: {upstream['pass']} (sha256={upstream['results_04_sha256'][:16]}...)")
        else:
            print(f"Upstream read-only check skipped: {upstream.get('reason')}")
        for r in case_rows:
            if not r["pass"]:
                print(f"FAIL CASE {r['id']}: expected={r['expected']} observed={r['observed']}")
        for r in deg_rows:
            if not r["pass"]:
                print(f"FAIL DEGENERATE {r['checker']}: caught={r['missed_by_degenerate']} expected={r['expected_misses']}")
        for r in mut_rows:
            if not r["pass"]:
                print(f"FAIL MUTATION {r['id']}: {r}")
        print(f"Result: {'PASS' if all_ok else 'FAIL'}")

    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
