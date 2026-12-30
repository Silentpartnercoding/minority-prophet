#!/usr/bin/env python3
"""Compare these contributed declared fixtures with the existing V10 checker."""
from __future__ import annotations
import copy
import importlib.util
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
DEFAULT_CHECKER = HERE.parent.parent / "vectors_04.py"

def load_checker(path):
    spec = importlib.util.spec_from_file_location("contributed_existing_vectors_04", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Cannot import existing checker: {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

def changed_fields(a,b,prefix=""):
    if isinstance(a,dict) and isinstance(b,dict) and a.keys()==b.keys():
        return {change for k in a for change in changed_fields(a[k],b[k],f"{prefix}.{k}" if prefix else k)}
    return set() if a==b else {prefix}

def evaluate(checker):
    fixture=json.loads((HERE/"cases.json").read_text())
    cases=fixture["cases"]
    base=cases[0]["input"]
    expected_changes=[{"reusePolicy.sourceRun"},{"reusePolicy.sourceObservationBoundary.end"}]
    for case,changes in zip(cases[1:], expected_changes, strict=True):
        if changed_fields(base, case["input"]) != changes:
            raise AssertionError(f"{case['id']}: not a single-field control")
    if not checker.authentic(copy.deepcopy(base["outputDirectory"][0])):
        raise AssertionError("Positive source receipt does not satisfy public fixture integrity marker")
    rows=[]
    for case in cases:
        observed=checker.run_sound(copy.deepcopy(case["input"]))
        rows.append({"id":case["id"],"pass":observed==case["expected"],"expected":case["expected"],"observed":observed})
    return rows

def main():
    checker=load_checker(Path(sys.argv[1]) if len(sys.argv)>1 else DEFAULT_CHECKER)
    rows=evaluate(checker)
    print(json.dumps(rows,indent=2))
    return 0 if all(row["pass"] for row in rows) else 1

if __name__=="__main__":
    raise SystemExit(main())
