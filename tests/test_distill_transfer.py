"""Paired source-mapping trials for the reviewed decision-brief fixture."""

import copy
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples" / "distill-loop"
sys.path.insert(0, str(ROOT / "scripts"))

from distill_loop.transfer import compare_transfer  # noqa: E402
from sync_control_plane.skill_runtime import manifest_digest  # noqa: E402


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


class TransferTests(unittest.TestCase):
    def setUp(self):
        context = read_json(EXAMPLE / "expected-after-promotion" / "next-run-context.json")
        self.source, = context["context_sources"]
        self.manifest = read_json(EXAMPLE / "expected" / self.source["manifest_path"])
        self.seed = read_json(EXAMPLE / "transfer-seed.json")
        self.trial = read_json(EXAMPLE / "transfer-trial.json")

    def compare(self, trial):
        return compare_transfer(source=self.source, manifest=self.manifest, trial=trial)

    def test_each_domain_reports_paired_key_accuracy_and_source_cost(self):
        for trial, keys, passes, sources in [(self.seed, 5, 3, 7), (self.trial, 4, 2, 6)]:
            with self.subTest(revision=trial["revision"]):
                result = self.compare(trial)
                self.assertEqual(result["recommendation"], "repeat_on_new_source")
                metrics = result["metrics"]
                self.assertEqual(metrics["keys"], keys)
                self.assertEqual(metrics["baseline_passes"], passes)
                self.assertEqual(metrics["candidate_passes"], keys)
                self.assertEqual(metrics["gains"], 2)
                self.assertEqual(metrics["regressions"], 0)
                self.assertEqual(metrics["baseline_source_refs"], keys)
                self.assertEqual(metrics["candidate_source_refs"], sources)
                self.assertEqual(metrics["extra_source_refs"], 2)
                self.assertIsNone(metrics["human_effort_minutes"])
                expected = {case["id"]: case["expected"] for case in trial["cases"]}
                for case in result["cases"]:
                    self.assertEqual(case["candidate"], expected[case["id"]])

    def test_baseline_on_conflict_really_uses_first_input(self):
        case = self.trial["cases"][0]
        self.trial["cases"] = [case]
        key = "show-4.public_opening"
        original = self.compare(self.trial)["cases"][0]
        self.assertEqual(original["baseline"][key], {
            "state": "agreed", "values": ["17:00"], "sources": ["printed-program"],
        })
        case["claims"].reverse()
        reversed_claims = self.compare(self.trial)["cases"][0]
        self.assertEqual(reversed_claims["baseline"][key], {
            "state": "agreed", "values": ["18:00"], "sources": ["door-schedule"],
        })
        self.assertEqual(reversed_claims["candidate"], original["candidate"])

    def test_distinct_attributes_alone_have_no_gain_or_false_conflict(self):
        self.trial["cases"] = [
            case for case in self.trial["cases"] if case["id"] == "exhibit-separate-attributes"
        ]
        result = self.compare(self.trial)
        self.assertEqual(result["recommendation"], "no_gain")
        case, = result["cases"]
        self.assertEqual(case["candidate"], case["baseline"])
        self.assertEqual({v["state"] for v in case["candidate"].values()}, {"agreed"})
        self.assertEqual(result["metrics"]["extra_source_refs"], 0)

    def test_regression_overrides_a_gain_on_another_key(self):
        # Alternate oracle: only the printed program is current. A method that
        # has no source-authority field will retain the superseded schedule.
        key = "show-4.public_opening"
        self.trial["cases"][0]["expected"][key] = {
            "state": "agreed", "values": ["17:00"], "sources": ["printed-program"],
        }
        result = self.compare(self.trial)
        self.assertEqual(result["recommendation"], "revise")
        self.assertEqual(result["metrics"]["regressions"], 1)
        self.assertEqual(result["metrics"]["gains"], 1)
        case = next(row for row in result["cases"] if row["id"] == "exhibit-time-conflict")
        self.assertEqual(case["correctness"][key], {"baseline": True, "candidate": False})

    def test_both_arms_wrong_requires_revision_despite_a_gain_elsewhere(self):
        key = "show-4.public_opening"
        self.trial["cases"][0]["expected"][key] = {
            "state": "agreed", "values": ["18:00"], "sources": ["door-schedule"],
        }
        result = self.compare(self.trial)
        case = next(row for row in result["cases"] if row["id"] == "exhibit-time-conflict")
        self.assertEqual(case["correctness"][key], {"baseline": False, "candidate": False})
        self.assertEqual(result["metrics"]["regressions"], 0)
        self.assertEqual(result["metrics"]["gains"], 1)
        self.assertEqual(result["recommendation"], "revise")

    def test_replay_is_deterministic_without_mutating_inputs(self):
        before = copy.deepcopy((self.source, self.manifest, self.trial))
        first = self.compare(self.trial)
        self.assertEqual(first, self.compare(self.trial))
        self.assertEqual(before, (self.source, self.manifest, self.trial))

    def test_relabelling_and_reordering_claims_cannot_create_a_second_sample(self):
        original = self.trial["cases"][0]
        self.trial["cases"] = [original]
        first = self.compare(self.trial)["cases"][0]
        relabelled = copy.deepcopy(original)
        relabelled.update(id="copy", domain="renamed")
        relabelled["claims"].reverse()
        for claim in relabelled["claims"]:
            claim["id"] = "copy-" + claim["id"]
        for oracle in relabelled["expected"].values():
            oracle["sources"] = ["copy-" + source for source in oracle["sources"]]
        self.trial["cases"] = [relabelled]
        second = self.compare(self.trial)["cases"][0]
        self.assertEqual(first["sample_id"], second["sample_id"])
        self.assertNotEqual(first["input_sha256"], second["input_sha256"])
        self.trial["cases"].append(original)
        with self.assertRaisesRegex(ValueError, "repeated sample"):
            self.compare(self.trial)

    def test_edited_manifest_and_unreviewed_source_are_withheld(self):
        self.manifest["purpose"] += " Changed after review."
        with self.assertRaises(ValueError):
            self.compare(self.trial)
        self.manifest = read_json(EXAMPLE / "expected" / self.source["manifest_path"])
        self.source["state"] = "distilled"
        with self.assertRaises(ValueError):
            self.compare(self.trial)

    def test_an_otherwise_matching_manifest_must_declare_the_mapped_move(self):
        self.manifest["method"]["moves"].remove("map_contradictions")
        digest = manifest_digest(self.manifest)
        self.manifest["integrity"]["manifest_sha256"] = digest
        self.source["manifest_sha256"] = digest
        with self.assertRaisesRegex(ValueError, "map_contradictions"):
            self.compare(self.trial)

    def test_ambiguous_ids_and_cross_key_oracle_sources_are_rejected(self):
        duplicate = copy.deepcopy(self.seed)
        claims = duplicate["cases"][0]["claims"]
        claims[1]["id"] = claims[0]["id"]
        with self.assertRaises(ValueError):
            self.compare(duplicate)
        case = self.seed["cases"][0]
        case["expected"]["crate-17.dock"]["sources"] = ["booking-slip"]
        with self.assertRaises(ValueError):
            self.compare(self.seed)


if __name__ == "__main__":
    unittest.main()
