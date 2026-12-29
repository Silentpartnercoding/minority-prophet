"""Tests for the draft-04 text and its executable vectors."""

from __future__ import annotations

import copy
import hashlib
import importlib.util
import json
import pathlib
import sys
import unittest
import xml.etree.ElementTree as ET

ROOT = pathlib.Path(__file__).resolve().parents[1]
PKG = ROOT / "research/verifier-evidence"
DRAFT = ROOT / "papers/ietf/draft-he-agentproto-verifier-evidence-04"

_spec = importlib.util.spec_from_file_location("ve_vectors_04", PKG / "vectors_04.py")
vec = importlib.util.module_from_spec(_spec)
sys.modules["ve_vectors_04"] = vec
_spec.loader.exec_module(vec)


def text(element):
    return " ".join("".join(element.itertext()).split())


class Draft04Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = DRAFT.with_suffix(".xml").read_text(encoding="utf-8")
        cls.root = ET.fromstring(cls.source)
        cls.rendered = " ".join(DRAFT.with_suffix(".txt").read_text(encoding="utf-8").split())

    def section(self, anchor):
        matches = [s for s in self.root.iter("section") if s.get("anchor") == anchor]
        self.assertEqual(len(matches), 1, anchor)
        return matches[0]

    def test_revision_and_date(self):
        self.assertEqual(self.root.get("docName"), "draft-he-agentproto-verifier-evidence-04")
        self.assertEqual(self.root.find("./front/seriesInfo").get("value"), self.root.get("docName"))
        self.assertEqual(self.root.find("./front/date").attrib,
                         {"year": "2026", "month": "December", "day": "29"})
        self.assertIn("29 December 2026", self.rendered)

    def test_existing_outcome_vocabulary(self):
        terms = [text(dt) for dt in self.section("outcomes").findall("./dl/dt")]
        self.assertEqual(terms, ["satisfied", "unsatisfied", "indeterminate", "not-evaluated"])

    def test_interrupted_checks_are_indeterminate(self):
        s = text(self.section("outcomes"))
        self.assertIn("An evaluator MUST NOT derive satisfied or unsatisfied from a host process exit status", s)
        self.assertIn("when the check, resolver, or required recording observer disconnected, crashed, or failed to flush", s)
        self.assertIn("Such results MUST be reported as indeterminate.", s)

    def test_unreachable_verifier_and_envelope_pairs(self):
        for anchor in ("terminology", "exr-1", "exr-2"):
            self.assertIn("verifier_unreachable", text(self.section(anchor)))
        self.assertIn("MUST NOT report the attempt as reachable-unexercised or shadowed-unreachable",
                      text(self.section("exr-2")))
        s = self.section("exr-1")
        self.assertIn("truthy error", text(s))
        self.assertIn("malformed sibling field", text(s))
        for value in ("null", "false", "0"):
            self.assertIn(value, [text(tt) for tt in s.iter("tt")])
        self.assertIn("an empty string, or an empty object", text(s))

    def test_completeness_and_run_binding(self):
        self.assertIn("HTTP 200", text(self.section("cmp-1")))
        self.assertIn("mid-stream", text(self.section("cmp-1")))
        s = text(self.section("cmp-2"))
        self.assertIn("Completion artifacts left by a prior run in a reused output directory MUST NOT satisfy completeness for a subsequent run ID.", s)
        for field in ("the run", "the check", "the input version", "the observation boundary"):
            self.assertIn(field, s)
        self.assertIn("label the evidence as reused", s)
        self.assertIn("The available exercise record", text(self.section("cmp-2").findall("t")[-1]))

    def test_companion_vector_follows_stale_artifact_vector(self):
        anchors = [s.get("anchor") for s in self.section("vectors").findall("section")]
        self.assertEqual(anchors[anchors.index("v9") + 1], "v10")
        s = text(self.section("v10"))
        for phrase in ("same input version", "same check revision", "valid, authentic PASS receipt",
                       "observer disconnects", "remains authentic for run A", "Run B is indeterminate"):
            self.assertIn(phrase, s)

    def test_credits_and_rendered_output(self):
        ack = text(self.section("ack"))
        self.assertIn("Duola Xu", ack)
        self.assertIn("Muntaser Syed", ack)
        self.assertIn("Acknowledgment does not imply endorsement", ack)
        html = DRAFT.with_suffix(".html").read_text(encoding="utf-8")
        self.assertIn("draft-he-agentproto-verifier-evidence-04", html)
        for anchor in ("v7", "v8", "v9", "v10"):
            self.assertIn(self.section(anchor).findtext("name"), self.rendered)

    def test_no_unrequested_public_additions(self):
        for forbidden in ("TBD", "TODO", "Wesleyan", "Zinglez"):
            self.assertNotIn(forbidden, self.source)
        self.assertNotIn("pollard", self.source.lower())
        previous = ROOT / "papers/ietf/draft-he-agentproto-verifier-evidence-03.xml"
        self.assertTrue(previous.is_file())
        old = previous.read_text(encoding="utf-8")
        for mention in ("Minority Prophet", "minority-prophet", "agent-security-verifier-matrix"):
            self.assertEqual(self.source.count(mention), old.count(mention))


class Vector04Tests(unittest.TestCase):
    def test_generated_results_are_current_and_deterministic(self):
        saved = (PKG / "results-04.json").read_bytes()
        generated = (json.dumps(vec.document(), indent=2, sort_keys=True) + "\n").encode()
        self.assertEqual(saved, generated)
        self.assertEqual(saved, (json.dumps(vec.document(), indent=2, sort_keys=True) + "\n").encode())
        digest = hashlib.sha256((PKG / "vectors_04.py").read_bytes()).hexdigest()
        self.assertEqual(json.loads(saved)["sourceDigests"]["vectors_04.py"], digest)

    def test_vectors_refer_to_existing_draft_sections(self):
        root = ET.parse(DRAFT.with_suffix(".xml")).getroot()
        anchors = {s.get("anchor"): s for s in root.iter("section")}
        for v in vec.document()["vectors"]:
            self.assertTrue(v["expectationsDeclaredBeforeRun"])
            anchor = "outcomes" if v["appendix"] == "6" else "v" + v["appendix"].split(".")[1]
            self.assertIn(anchor, anchors)

    def test_unreachable_verifier_differs_from_unexercised_paths(self):
        r = vec.v7()
        reached = r["sound"]["positive"][0]
        failed = r["sound"]["negativeControl"][0]
        self.assertEqual(reached["outcome"], r["expectedOutcomes"]["positive"])
        self.assertTrue(reached["exercised"])
        self.assertEqual(failed, {"outcome": vec.INDETERMINATE,
                                  "annotation": "verifier_unreachable", "exercised": False})
        self.assertNotEqual(failed, r["degenerate"]["negativeControl"][0])

    def test_envelope_pairs_and_streams_separate_sound_from_degenerate_checks(self):
        for fn in (vec.v7_malformed, vec.v7_benign, vec.v8):
            with self.subTest(vector=fn.__name__):
                r = fn()
                for population in ("positive", "negativeControl"):
                    self.assertTrue(r["sound"][population])
                    self.assertEqual(set(r["sound"][population]), {r["expectedOutcomes"][population]})
                self.assertNotEqual(r["sound"], r["degenerate"])
        self.assertEqual([e["error"] for e in vec.v7_benign()["fixtures"]["positive"]],
                         [None, False, 0, "", {}])

    def test_truncated_stream_is_detected_even_with_all_records_received(self):
        response = copy.deepcopy(vec.v8()["fixtures"]["positive"][0])
        response["endObserved"] = False
        self.assertEqual(vec.stream_sound(response), vec.INDETERMINATE)
        response["endObserved"] = True
        self.assertEqual(vec.stream_sound(response), vec.SATISFIED)

    def test_stale_artifact_does_not_complete_later_run(self):
        r = vec.v9()
        self.assertEqual(r["sound"]["positive"][0]["completeness"], vec.SATISFIED)
        self.assertEqual(r["sound"]["negativeControl"][0]["completeness"], vec.INDETERMINATE)
        self.assertEqual(r["degenerate"]["negativeControl"][0]["completeness"], vec.SATISFIED)

    def test_matched_pair_preserves_earlier_authentic_receipt(self):
        r = vec.v10()
        a = r["fixtures"]["positive"][0]
        b = r["fixtures"]["negativeControl"][0]
        for field in ("check", "checkRevision", "inputVersion"):
            self.assertEqual(a["target"][field], b["target"][field])
        self.assertNotEqual(a["target"]["run"], b["target"]["run"])
        self.assertEqual(a["outputDirectory"], b["outputDirectory"])
        self.assertEqual(a["outputDirectory"][0]["receipt"], "PASS")
        self.assertTrue(vec.authentic(a["outputDirectory"][0]))
        self.assertEqual(r["sound"]["positive"][0]["outcome"], vec.SATISFIED)
        self.assertEqual(r["sound"]["negativeControl"][0],
                         {"outcome": vec.INDETERMINATE, "completeness": vec.INDETERMINATE, "fresh": False})
        completed_b = vec.completed_case("B")
        self.assertEqual(vec.run_sound(completed_b)["outcome"], vec.SATISFIED)

    def test_each_binding_field_is_required_and_must_match(self):
        for field in vec.BINDING:
            with self.subTest(field=field):
                case = vec.completed_case("B")
                record = case["outputDirectory"][0]
                record[field] = "different"
                case["outputDirectory"][0] = vec.seal(record)
                self.assertEqual(vec.run_sound(case)["outcome"], vec.INDETERMINATE)
                del case["outputDirectory"][0][field]
                case["outputDirectory"][0] = vec.seal(case["outputDirectory"][0])
                self.assertEqual(vec.run_sound(case)["outcome"], vec.INDETERMINATE)
        self.assertEqual(vec.run_sound(vec.completed_case("B"))["outcome"], vec.SATISFIED)

    def test_altered_receipt_is_rejected(self):
        case = vec.completed_case("B")
        case["outputDirectory"][0]["outcome"] = vec.UNSATISFIED
        self.assertEqual(vec.run_sound(case)["outcome"], vec.INDETERMINATE)
        self.assertEqual(vec.run_sound(vec.completed_case("B", vec.UNSATISFIED))["outcome"],
                         vec.UNSATISFIED)

    def test_reuse_requires_explicit_prior_permission(self):
        r = vec.v10()["explicitReuse"]
        self.assertEqual(r["outcome"], vec.INDETERMINATE)
        self.assertEqual(r["completeness"], vec.INDETERMINATE)
        self.assertFalse(r["fresh"])
        self.assertEqual(r["reusedEvidence"]["kind"], "reused")
        self.assertEqual(r["reusedEvidence"]["originalBinding"], vec.context("A"))
        self.assertNotIn("reusedEvidence", vec.run_sound(vec.stale_case()))

        for denied in (
            {"permitted": False, "declaredBeforeRun": True},
            {"permitted": True, "declaredBeforeRun": False},
            {"permitted": True, "declaredBeforeRun": True},
        ):
            case = vec.stale_case()
            case["reusePolicy"] = {
                **denied, "sourceRun": "A",
                "sourceObservationBoundary": {"start": "start", "end": "end"},
            }
            self.assertEqual("reusedEvidence" in vec.run_sound(case),
                             denied == {"permitted": True, "declaredBeforeRun": True})
            case["target"]["inputVersion"] = "input-v2"
            self.assertNotIn("reusedEvidence", vec.run_sound(case))

    def test_host_and_transport_success_do_not_hide_failed_observations(self):
        r = vec.v11()
        self.assertEqual([x["outcome"] for x in r["sound"]["positive"]],
                         [vec.SATISFIED, vec.UNSATISFIED])
        self.assertEqual(len(r["sound"]["negativeControl"]), 4)
        self.assertEqual({x["outcome"] for x in r["sound"]["negativeControl"]}, {vec.INDETERMINATE})
        self.assertEqual({x["outcome"] for x in r["degenerate"]["negativeControl"]}, {vec.SATISFIED})


if __name__ == "__main__":
    unittest.main()
