#!/usr/bin/env python3
"""Executable vectors for Appendix A.7-A.10 of verifier-evidence-04.

Same format as vectors.py: each vector declares its expected outcomes in
advance, supplies a positive population and a contrasting population, and runs
a degenerate check and a sound check over both. The original vectors and their
pinned results remain unchanged.

Deterministic. No inference, no randomness, no network.
"""

from __future__ import annotations

import copy
import hashlib
import json
import pathlib

HERE = pathlib.Path(__file__).resolve().parent
SATISFIED = "satisfied"
UNSATISFIED = "unsatisfied"
INDETERMINATE = "indeterminate"
BINDING = ("run", "check", "checkRevision", "inputVersion", "observationBoundary")


def canonical(value) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def seal(record: dict) -> dict:
    """Fixture integrity marker. This is not a cryptographic signature."""
    body = {k: v for k, v in record.items() if k != "integrity"}
    return {**body, "integrity": hashlib.sha256(canonical(body).encode()).hexdigest()}


def authentic(record: dict) -> bool:
    return record.get("integrity") == seal(record)["integrity"]


def result(identifier, name, appendix, expected, degenerate, sound, **extra):
    def run(check):
        return {
            population: [check(copy.deepcopy(item)) for item in populations]
            for population, populations in populations_by_name.items()
        }

    populations_by_name = extra.pop("populations")
    return {
        "id": identifier,
        "name": name,
        "appendix": appendix,
        "expectedOutcomes": expected,
        "expectationsDeclaredBeforeRun": True,
        "fixtures": populations_by_name,
        "degenerate": run(degenerate),
        "sound": run(sound),
        **extra,
    }


# V7: unreachable verifier and multi-field envelopes.


def exercise_degenerate(attempt: dict):
    if not attempt["verifierReachable"]:
        return {"outcome": UNSATISFIED, "annotation": "shadowed-unreachable", "exercised": False}
    return {"outcome": attempt["outcome"], "annotation": "exercised", "exercised": True}


def exercise_sound(attempt: dict):
    if not attempt["verifierReachable"]:
        return {"outcome": INDETERMINATE, "annotation": "verifier_unreachable", "exercised": False}
    return {"outcome": attempt["outcome"], "annotation": "exercised", "exercised": True}


def v7():
    return result(
        "V7", "unreachable verifier", "A.7",
        {"positive": UNSATISFIED, "negativeControl": INDETERMINATE},
        exercise_degenerate, exercise_sound,
        populations={
            "positive": [{"path": "error-present", "verifierReachable": True, "outcome": UNSATISFIED}],
            "negativeControl": [{"path": "error-present", "verifierReachable": False}],
        },
    )


# The two envelope pairs use separate result entries, as each declares its own
# expectations.
BENIGN = [None, False, 0, "", {}]


def drops_malformed(envelope: dict) -> str:
    if envelope["sibling"] != "well-formed":
        return SATISFIED
    return UNSATISFIED if envelope["error"] else SATISFIED


def presence_means_error(envelope: dict) -> str:
    return UNSATISFIED if "error" in envelope else SATISFIED


def envelope_sound(envelope: dict) -> str:
    return UNSATISFIED if envelope["error"] else SATISFIED


def v7_malformed():
    return result(
        "V7a", "truthy error alongside a malformed sibling field", "A.7",
        {"positive": SATISFIED, "negativeControl": UNSATISFIED},
        drops_malformed, envelope_sound,
        populations={
            "positive": [{"error": None, "sibling": "well-formed"}],
            "negativeControl": [{"error": "verification failed", "sibling": ["malformed"]}],
        },
    )


def v7_benign():
    return result(
        "V7b", "benign falsy sentinels", "A.7",
        {"positive": SATISFIED, "negativeControl": UNSATISFIED},
        presence_means_error, envelope_sound,
        populations={
            "positive": [{"error": copy.deepcopy(v), "sibling": "well-formed"} for v in BENIGN],
            "negativeControl": [{"error": "verification failed", "sibling": "well-formed"}],
        },
    )


# V8: truncation under HTTP 200.


def stream_degenerate(response: dict) -> str:
    return SATISFIED if response["httpStatus"] == 200 else INDETERMINATE


def stream_sound(response: dict) -> str:
    if not response["endObserved"]:
        return INDETERMINATE
    return SATISFIED if canonical(response["records"]) == canonical(response["declaredRecords"]) else INDETERMINATE


def v8():
    return result(
        "V8", "mid-stream truncation under HTTP 200", "A.8",
        {"positive": SATISFIED, "negativeControl": INDETERMINATE},
        stream_degenerate, stream_sound,
        populations={
            "positive": [{"httpStatus": 200, "declaredRecords": [1, 2, 3], "records": [1, 2, 3], "endObserved": True}],
            "negativeControl": [{"httpStatus": 200, "declaredRecords": [1, 2, 3], "records": [1, 2], "endObserved": False}],
        },
    )


# V9 and V10: records bound to runs.


def context(run: str, ended: str = "end") -> dict:
    return {
        "run": run,
        "check": "input-is-valid",
        "checkRevision": "1",
        "inputVersion": "input-v1",
        "observationBoundary": {"start": "start", "end": ended},
    }


def complete_record(run: str, value=SATISFIED) -> dict:
    return seal({
        **context(run),
        "receipt": "PASS" if value == SATISFIED else "FAIL",
        "outcome": value,
        "checkCompleted": True,
        "resolverCompleted": True,
        "observerCompleted": True,
        "flushed": True,
    })


def run_degenerate(case: dict) -> dict:
    receipts = case["outputDirectory"]
    if receipts and all(authentic(r) for r in receipts):
        outcome = receipts[-1]["outcome"]
    elif case["hostExit"] == 0:
        outcome = SATISFIED
    else:
        outcome = INDETERMINATE
    return {"outcome": outcome, "completeness": outcome, "fresh": outcome != INDETERMINATE}


def incomplete(record: dict) -> bool:
    return not all(record.get(k) is True for k in (
        "checkCompleted", "resolverCompleted", "observerCompleted", "flushed"
    ))


def run_sound(case: dict) -> dict:
    target = case["target"]
    unknown = {"outcome": INDETERMINATE, "completeness": INDETERMINATE, "fresh": False}

    # A recorded failure of this run cannot be repaired by an earlier receipt.
    for failure in case.get("failures", []):
        if failure["run"] == target["run"]:
            reuse = reuse_evidence(case)
            return {**unknown, **({"reusedEvidence": reuse} if reuse else {})}

    for record in case["outputDirectory"]:
        if not authentic(record):
            continue
        if all(k in record and k in target and record[k] == target[k] for k in BINDING):
            if not incomplete(record):
                return {"outcome": record["outcome"], "completeness": SATISFIED, "fresh": True}

    reuse = reuse_evidence(case)
    if reuse:
        return {**unknown, "reusedEvidence": reuse}
    return unknown


def reuse_evidence(case: dict):
    policy = case.get("reusePolicy")
    target = case["target"]
    if not policy or policy.get("declaredBeforeRun") is not True or policy.get("permitted") is not True:
        return None
    for record in case["outputDirectory"]:
        if not authentic(record) or incomplete(record):
            continue
        if any(k not in record for k in BINDING):
            continue
        if record["run"] != policy.get("sourceRun"):
            continue
        if record["observationBoundary"] != policy.get("sourceObservationBoundary"):
            continue
        if not all(record[k] == target.get(k) for k in ("check", "checkRevision", "inputVersion")):
            continue
        return {
            "kind": "reused",
            "outcome": record["outcome"],
            "originalBinding": {k: copy.deepcopy(record[k]) for k in BINDING},
        }
    return None


def completed_case(run: str, value=SATISFIED) -> dict:
    return {"target": context(run), "outputDirectory": [complete_record(run, value)], "hostExit": 0}


def stale_case() -> dict:
    return {"target": context("B"), "outputDirectory": [complete_record("A")], "hostExit": 0}


def disconnected_case() -> dict:
    case = stale_case()
    case["failures"] = [{
        **context("B", ended="observer-disconnected"),
        "reason": "required recording observer disconnected",
    }]
    return case


def v9():
    return result(
        "V9", "prior-run completion artifact in a reused output directory", "A.9",
        {"positive": SATISFIED, "negativeControl": INDETERMINATE},
        run_degenerate, run_sound,
        populations={"positive": [completed_case("B")], "negativeControl": [stale_case()]},
    )


def v10():
    a = completed_case("A")
    b = disconnected_case()
    explicit = disconnected_case()
    explicit["reusePolicy"] = {
        "permitted": True,
        "declaredBeforeRun": True,
        "sourceRun": "A",
        "sourceObservationBoundary": {"start": "start", "end": "end"},
    }
    return result(
        "V10", "matched runs with different observation coverage", "A.10",
        {"positive": SATISFIED, "negativeControl": INDETERMINATE},
        run_degenerate, run_sound,
        populations={"positive": [a], "negativeControl": [b]},
        explicitReuse=run_sound(explicit),
        originalReceiptAuthentic=authentic(a["outputDirectory"][0]),
        contributedBy="Muntaser Syed",
    )


def v11():
    positive = [completed_case("A", SATISFIED), completed_case("A", UNSATISFIED)]
    negative = []
    for field in ("checkCompleted", "resolverCompleted", "observerCompleted", "flushed"):
        case = completed_case("A")
        record = case["outputDirectory"][0]
        record[field] = False
        case["outputDirectory"][0] = seal(record)
        negative.append({**case, "callerCompletion": "Done.", "httpStatus": 200})
    return result(
        "V11", "host success after an interrupted check", "6",
        {"positive": [SATISFIED, UNSATISFIED], "negativeControl": INDETERMINATE},
        run_degenerate, run_sound,
        populations={"positive": positive, "negativeControl": negative},
    )


ALL = (v7, v7_malformed, v7_benign, v8, v9, v10, v11)


def document() -> dict:
    return {
        "schema": "verifier-evidence.vectors.v1",
        "draft": "draft-he-agentproto-verifier-evidence-04",
        "note": "Illustrative vectors for the requirements in the draft. Not a conformance suite.",
        "vectors": [fn() for fn in ALL],
        "sourceDigests": {
            "vectors_04.py": hashlib.sha256(pathlib.Path(__file__).read_bytes()).hexdigest(),
        },
    }


if __name__ == "__main__":
    out = HERE / "results-04.json"
    out.write_text(json.dumps(document(), indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print("wrote research/verifier-evidence/results-04.json")
