"""Copy-collapse counts follow Defs.rootsOf and Copy.addCopy_rootSet.

Five receipts that record one parent are one root. Five parentless receipts are
five roots. A mix collapses per root. The AMEP and Agent WEX files are
exploratory fixtures, not canonical evidence.
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from provenance.copy_collapse import (
    Receipt,
    collapse,
    collapse_path,
    format_report,
    load_document,
)
from provenance.graph import CycleError

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "provenance" / "fixtures" / "copy-collapse"


def run_cli(*paths: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "provenance.copy_collapse", *[str(path) for path in paths]],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )


class CardinalityTests(unittest.TestCase):
    def test_five_items_one_root(self):
        receipts = [Receipt(f"c{i}", ("src",)) for i in range(1, 6)]
        report = collapse(receipts)
        self.assertEqual(report.input_count, 5)
        self.assertEqual(report.independent_root_count, 1)
        self.assertEqual(report.groups, (("src", ("c1", "c2", "c3", "c4", "c5")),))

    def test_five_items_five_roots(self):
        receipts = [Receipt(name, ()) for name in "abcde"]
        report = collapse(receipts)
        self.assertEqual(report.input_count, 5)
        self.assertEqual(report.independent_root_count, 5)
        self.assertEqual(
            report.groups,
            tuple((name, (name,)) for name in "abcde"),
        )

    def test_mixed_collapses_per_root(self):
        receipts = [
            Receipt("a1", ("A",)),
            Receipt("a2", ("A",)),
            Receipt("a3", ("A",)),
            Receipt("b1", ("B",)),
            Receipt("b2", ("B",)),
        ]
        report = collapse(receipts)
        self.assertEqual(report.input_count, 5)
        self.assertEqual(report.independent_root_count, 2)
        self.assertEqual(
            report.groups,
            (("A", ("a1", "a2", "a3")), ("B", ("b1", "b2"))),
        )

    def test_recorded_copy_chain_is_one_root(self):
        """The receipt form of fiveCopies: the root plus four addCopy steps."""

        receipts = [Receipt("r0", ())] + [Receipt(f"c{i}", ("r0",)) for i in range(1, 5)]
        report = collapse(receipts)
        self.assertEqual(report.input_count, 5)
        self.assertEqual(report.independent_root_count, 1)
        self.assertEqual(report.groups[0][0], "r0")
        self.assertEqual(report.groups[0][1], ("r0", "c1", "c2", "c3", "c4"))

    def test_parentless_path_is_not_merged(self):
        """path_indep_two: no parent edges, so three receipts stay three roots."""

        report = collapse([Receipt("A", ()), Receipt("B", ()), Receipt("C", ())])
        self.assertEqual(report.independent_root_count, 3)

    def test_indirect_copy_chain_collapses(self):
        report = collapse([
            Receipt("r0", ()),
            Receipt("c1", ("r0",)),
            Receipt("c2", ("c1",)),
        ])
        self.assertEqual(report.independent_root_count, 1)
        self.assertEqual(report.groups[0][1], ("r0", "c1", "c2"))

    def test_two_recorded_parents_keep_both_roots(self):
        report = collapse([
            Receipt("a", ()),
            Receipt("b", ()),
            Receipt("c", ("a", "b")),
        ])
        self.assertEqual(report.independent_root_count, 2)
        self.assertEqual(report.groups, (("a", ("a", "c")), ("b", ("b", "c"))))

    def test_read_from_doi_aliases_are_one_source_root(self):
        report = load_document({"items": [
            {"id": "reader-1", "read_from": ["https://doi.org/10.1000/the-one-paper"]},
            {"id": "reader-2", "read_from": ["10.1000/the-one-paper"]},
        ]})
        self.assertEqual(report.input_count, 2)
        self.assertEqual(report.independent_root_count, 1)
        self.assertEqual(report.groups[0][0], "source:10.1000/the-one-paper")

    def test_cycle_is_refused(self):
        with self.assertRaises(CycleError):
            collapse([Receipt("a", ("b",)), Receipt("b", ("a",))])

    def test_duplicate_id_is_refused(self):
        with self.assertRaises(ValueError):
            collapse([Receipt("a", ()), Receipt("a", ())])


class FixtureTests(unittest.TestCase):
    def test_generic_files_match_the_three_cases(self):
        one = collapse_path(FIXTURES / "five-copies-one-root.json")
        five = collapse_path(FIXTURES / "five-distinct-roots.json")
        mixed = collapse_path(FIXTURES / "mixed-two-roots.json")
        self.assertEqual((one.input_count, one.independent_root_count), (5, 1))
        self.assertEqual((five.input_count, five.independent_root_count), (5, 5))
        self.assertEqual((mixed.input_count, mixed.independent_root_count), (5, 2))
        self.assertEqual(mixed.groups[0][1], ("a1", "a2", "a3"))
        self.assertEqual(mixed.groups[1][1], ("b1", "b2"))

    def test_amep_worked_case_collapses_citations_of_one_mandate(self):
        report = collapse_path(FIXTURES / "amep-worked-case-1.json")
        self.assertEqual(report.input_count, 10)
        self.assertEqual(report.independent_root_count, 1)
        self.assertEqual(report.grant_table_rows, 4)
        self.assertEqual(report.distinct_grant_pairs, 3)
        root, items = report.groups[0]
        self.assertEqual(root, "scope-FIN-3678")
        self.assertEqual(items[0], "scope-FIN-3678")
        self.assertEqual(len(items), 10)
        self.assertIn("inv-push", items)
        self.assertIn("cs-push", items)

    def test_expect_member_is_not_an_input(self):
        document = json.loads((FIXTURES / "amep-worked-case-1.json").read_text(encoding="utf-8"))
        document["expect"] = {"independent_root_count": 99, "input_count": 1}
        report = load_document(document)
        self.assertEqual(report.independent_root_count, 1)
        self.assertEqual(report.input_count, 10)

    def test_amep_packet_lists_use_the_same_walk(self):
        document = {
            "mandates": [{
                "id": "m",
                "claims": {"actions": ["fs.read"], "resources": ["repo:app/*"]},
            }],
            "invocations": [
                {"id": "i1", "authority_ref": "m"},
                {"id": "i2", "authority_ref": "m"},
            ],
            "effects": [{"id": "e1", "invocation": "i1"}],
        }
        report = load_document(document)
        self.assertEqual(report.independent_root_count, 1)
        self.assertEqual(report.grant_table_rows, 1)
        self.assertEqual(report.distinct_grant_pairs, 1)
        self.assertEqual(report.groups[0][1], ("m", "i1", "i2", "e1"))

    def test_wex_five_nodes_one_controller(self):
        report = collapse_path(FIXTURES / "wex-many-nodes-one-controller.json")
        self.assertEqual(report.input_count, 5)
        self.assertEqual(report.independent_root_count, 1)
        root, items = report.groups[0]
        self.assertEqual(root, "ctrl-1")
        self.assertEqual(len(items), 5)
        self.assertTrue(all(item.startswith("node-") for item in items))

    def test_wex_unmapped_nodes_are_their_own_controllers(self):
        report = load_document({"observations": [
            {"nodeId": "node-a", "controllerGroupId": None, "participantId": None,
             "outcome": "success", "observedAt": "2026-08-19T00:00:00Z"},
            {"nodeId": "node-b", "controllerGroupId": None, "participantId": None,
             "outcome": "success", "observedAt": "2026-08-19T00:01:00Z"},
        ]})
        self.assertEqual(report.independent_root_count, 2)
        self.assertEqual({group[0] for group in report.groups}, {"node-a", "node-b"})

    def test_wex_participants_do_not_split_a_controller(self):
        report = load_document({"observations": [
            {"nodeId": "node-a", "controllerGroupId": "ctrl-1", "participantId": "party-1",
             "outcome": "success", "observedAt": "2026-08-19T00:00:00Z"},
            {"nodeId": "node-b", "controllerGroupId": "ctrl-1", "participantId": "party-2",
             "outcome": "success", "observedAt": "2026-08-19T00:01:00Z"},
        ]})
        self.assertEqual(report.independent_root_count, 1)
        self.assertEqual(report.groups[0][0], "ctrl-1")

    def test_wex_provenance_root_when_no_controller_field(self):
        report = load_document({"receipts": [
            {"provenanceRootId": "route-1", "attestation": {"keyId": "wexkey_000000000000000000000001"}},
            {"provenanceRootId": "route-1", "attestation": {"keyId": "wexkey_000000000000000000000002"}},
            {"provenanceRootId": "route-2", "attestation": {"keyId": "wexkey_000000000000000000000003"}},
        ]})
        self.assertEqual(report.input_count, 3)
        self.assertEqual(report.independent_root_count, 2)

    def test_signature_placeholder_does_not_change_the_count(self):
        document = json.loads(
            (FIXTURES / "wex-many-nodes-one-controller.json").read_text(encoding="utf-8")
        )
        for row in document["observations"]:
            row["attestation"]["signature"] = "different-placeholder"
        self.assertEqual(load_document(document).independent_root_count, 1)


class CliTests(unittest.TestCase):
    def test_cli_prints_both_fixture_sets(self):
        amep = FIXTURES / "amep-worked-case-1.json"
        wex = FIXTURES / "wex-many-nodes-one-controller.json"
        result = run_cli(amep, wex)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            result.stdout,
            f"file: {amep}\n{format_report(collapse_path(amep))}\n"
            f"file: {wex}\n{format_report(collapse_path(wex))}",
        )
        self.assertIn("independent_root_count: 1", result.stdout)
        self.assertIn("grant_table_rows: 4", result.stdout)
        self.assertIn("distinct_grant_pairs: 3", result.stdout)
        self.assertIn("- root: ctrl-1", result.stdout)

    def test_cli_cardinality_fixtures(self):
        paths = [
            FIXTURES / "five-copies-one-root.json",
            FIXTURES / "five-distinct-roots.json",
            FIXTURES / "mixed-two-roots.json",
        ]
        result = run_cli(*paths)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.count("independent_root_count: 1"), 1)
        self.assertIn("independent_root_count: 5", result.stdout)
        self.assertIn("independent_root_count: 2", result.stdout)

    def test_cli_refuses_a_cycle(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "cycle.json"
            path.write_text(json.dumps({"items": [
                {"id": "a", "parents": ["b"]},
                {"id": "b", "parents": ["a"]},
            ]}), encoding="utf-8")
            refused = run_cli(path)
        self.assertEqual(refused.returncode, 1)
        self.assertIn("derivation cycle", refused.stderr)
        self.assertNotIn("independent_root_count", refused.stdout)


if __name__ == "__main__":
    unittest.main()
