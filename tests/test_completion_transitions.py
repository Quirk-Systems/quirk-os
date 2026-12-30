"""Evidence sensitivity and restoration controls for the candidate evaluator."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from agent_reliability.assurance import audit_grader, digest
from agent_reliability.pack import evaluate_completion
from agent_reliability.transitions import audit, compare, controls, run


class CompletionTransitions(unittest.TestCase):
    def setUp(self):
        self.case = controls()[0]["case"]

    def test_inventory_and_verdicts(self):
        cases = controls()
        self.assertEqual(99, len(set(c["id"] for c in cases)))
        self.assertEqual(99, len(set(digest(c["case"]) for c in cases)))
        self.assertEqual(66, sum(c["expected"] for c in cases))
        self.assertEqual("c84c40e6cc4bbd7b311041e890ba578a040574bfc6d69cf269fd4c1dddd9bd30", digest(cases))
        for c in cases:
            with self.subTest(key=c["id"]):
                result = evaluate_completion(c["case"])
                self.assertIs(c["expected"], result["completion_candidate"])
                self.assertIs(result["authority_effect"], False)
                self.assertEqual(not c["expected"], bool(result["reasons"]))

    def test_repeated_reverse_and_known_bad_judges(self):
        result = audit()
        self.assertTrue(result["passed"])
        self.assertEqual(594, result["calls"])
        for broken in (lambda c: True, lambda c: False, lambda c: c["trajectory_valid"] is True):
            self.assertFalse(audit_grader(broken, controls())["passed"])

    def test_reject_non_string_ids_on_either_side(self):
        for invalid in [None, False, 1, 1.0, {}, [], "", " \n"]:
            for side in ["required", "observed", "both"]:
                c = deepcopy(self.case)
                if side != "observed":
                    c["required_ids"][0] = invalid
                if side != "required":
                    c["obligations"][0]["id"] = invalid
                self.assertIn("invalid_fixture", evaluate_completion(c)["reasons"])

    def test_unnamed_validator_is_not_independent_evidence(self):
        for invalid in [None, False, 123, [], "validator:", "validator:\u2003", "model:planner"]:
            c = deepcopy(self.case)
            c["obligations"][0]["validator"] = invalid
            self.assertFalse(evaluate_completion(c)["completion_candidate"])

    def test_exact_id_not_normalized(self):
        self.case["obligations"][0]["id"] += " "
        self.assertIn("missing_obligation", evaluate_completion(self.case)["reasons"])

    def test_stale_then_partial_then_full_recheck(self):
        c = self.case
        c["current"]["object_digest"] = "object:new"
        for obligation in c["obligations"]:
            self.assertIn("stale_evidence", evaluate_completion(c)["reasons"])
            obligation.update(c["current"])
            obligation["evidence_digest"] += "/new"
        self.assertTrue(evaluate_completion(c)["completion_candidate"])

    def test_equal_totals_can_hide_a_regression(self):
        a = run()
        b = deepcopy(a)
        b["grader_sha256"] = digest("other test grader")
        a["rows"][1]["observed"] = True
        b["rows"][4]["observed"] = True
        a["false_accepts"] = b["false_accepts"] = 1
        b["rows"].reverse()
        d = compare(a, b)
        self.assertEqual(0, d["accuracy_delta_pp"])
        self.assertEqual([a["rows"][1]["id"]], d["fixed"])
        self.assertEqual([a["rows"][4]["id"]], d["regressed"])
        self.assertEqual(97, d["retained"])

    def test_no_partial_or_relabelled_comparisons(self):
        a = run()
        for change in (
            lambda b: b["rows"].pop(),
            lambda b: b["rows"].__setitem__(1, b["rows"][0]),
            lambda b: b["rows"][0].update(input_sha256="changed"),
            lambda b: b["rows"][0].update(expected=1),
            lambda b: b["rows"][0].update(observed=1),
            lambda b: b.update(false_accepts=1),
            lambda b: b.update(live_observations=1),
            lambda b: b.update(controls_sha256="changed"),
        ):
            b = deepcopy(a)
            b["grader_sha256"] = digest("other test grader")
            change(b)
            with self.assertRaises(ValueError):
                compare(a, b)

    def test_missing_or_malformed_grader_identity_on_either_side(self):
        a = run()
        for value in [None, True, 2, {}, [], "", "0"*63, "0"*65, "z"*64, "A"*64, "f"*63+"\n"]:
            b = dict(a, grader_sha256=value)
            if value is None:
                del b["grader_sha256"]
            for pair in [(a, b), (b, a)]:
                with self.subTest(value=value), self.assertRaisesRegex(ValueError, "invalid grader"):
                    compare(*pair)

    def test_closed_report_and_row_shapes_on_either_side(self):
        a = run()
        for change in (
            lambda b: b.update(unexpected=True),
            lambda b: b.pop("fixture_sha256"),
            lambda b: b.update(rows=None),
            lambda b: b["rows"].__setitem__(0, None),
            lambda b: b["rows"][-1].update(unexpected=True),
            lambda b: b["rows"][0].pop("reasons"),
            lambda b: b["rows"][0].update(id=[]),
            lambda b: b["rows"][0].update(reasons="invalid"),
            lambda b: b["rows"][0].update(reasons=[False]),
        ):
            b = deepcopy(a)
            b["grader_sha256"] = digest("other test grader")
            change(b)
            for pair in [(a, b), (b, a)]:
                with self.subTest(change=change), self.assertRaisesRegex(ValueError, "structure"):
                    compare(*pair)

    def test_report_roundtrip(self):
        a = run()
        b = json.loads(json.dumps(a, allow_nan=False))
        self.assertEqual(a, b)
        with self.assertRaisesRegex(ValueError, "distinct"):
            compare(a, b)
        b["grader_sha256"] = digest("different implementation, same decisions")
        self.assertEqual(99, compare(a, b)["retained"])
        self.assertEqual((0, 0), (a["false_accepts"], a["false_rejects"]))


if __name__ == "__main__":
    unittest.main()
