"""Drive the transfer trial through the CLI and real on-disk promotion path."""

import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples" / "distill-loop"
SEED = EXAMPLE / "transfer-seed.json"
FOLLOWUP = EXAMPLE / "transfer-trial.json"
sys.path.insert(0, str(ROOT / "scripts"))

from distill_loop.__main__ import main  # noqa: E402
from distill_loop.common import sha256_json  # noqa: E402


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def invoke(*args):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = main([str(arg) for arg in args])
    return code, out.getvalue(), err.getvalue()


class TransferCliTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.temp = Path(directory.name)
        self.root = self.temp / "candidate"
        self.promotion = read_json(EXAMPLE / "promotion-receipt.json")
        code, out, err = invoke(
            "distill", "--root", self.root, "--repo", ROOT, "--write",
            "--receipt", EXAMPLE / "run-receipt.json", "--trace", EXAMPLE / "run-trace.json",
        )
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out)["outcome"], "distilled")

    def promote(self):
        code, out, err = invoke(
            "promote", "--root", self.root, "--repo", ROOT, "--write",
            "--receipt", EXAMPLE / "promotion-receipt.json",
            "--eval-suite", EXAMPLE / "reviewed-eval-suite.json",
        )
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out)["outcome"], "promoted")

    def transfer(self, trial, after=None):
        args = [
            "transfer-trial", "--root", self.root, "--candidate", self.promotion["candidate_id"], "--trial", trial,
        ]
        if after is not None:
            args.extend(["--after", after])
        return invoke(*args)

    def refused(self, trial, after=None):
        code, out, err = self.transfer(trial, after)
        self.assertNotEqual(code, 0)
        self.assertEqual(out, "")
        error = json.loads(err)
        self.assertEqual(error["error"], "TRANSFER_TRIAL_REFUSED")
        self.assertTrue(error["detail"])
        return error["detail"]

    def trial_file(self, name, contents):
        path = self.temp / name
        path.write_text(json.dumps(contents), encoding="utf-8")
        return path

    def test_pending_and_subsequently_tampered_candidates_are_withheld(self):
        self.assertIn("absent from reviewed candidate context", self.refused(FOLLOWUP, SEED))
        self.promote()
        (self.root / self.promotion["eval_suite_ref"]).write_text("[]", encoding="utf-8")
        self.assertIn("eval suite", self.refused(FOLLOWUP, SEED))

    def test_malformed_input_and_duplicate_case_ids_fail_closed(self):
        self.promote()
        broken = self.temp / "broken.json"
        broken.write_text("{", encoding="utf-8")
        self.refused(broken)
        broken.write_text('{"revision":"one","revision":"two","cases":[]}', encoding="utf-8")
        self.assertIn("duplicate JSON field", self.refused(broken))
        repeated = read_json(FOLLOWUP)
        repeated["cases"][1]["id"] = repeated["cases"][0]["id"]
        detail = self.refused(self.trial_file("repeated.json", repeated))
        self.assertIn("duplicate case id", detail)

    def test_same_seed_cannot_justify_a_second_lap_under_new_labels(self):
        self.promote()
        self.refused(SEED, SEED)
        copy = read_json(SEED)
        copy["revision"] = "renamed-seed"
        for case in copy["cases"]:
            case.update(domain="second-round", id="copy-" + case["id"])
            case["claims"].reverse()
            for claim in case["claims"]:
                claim["id"] = "copy-" + claim["id"]
            for entry in case["expected"].values():
                entry["sources"] = ["copy-" + source for source in entry["sources"]]
        self.assertIn("sample_id", self.refused(self.trial_file("relabeled.json", copy), SEED))

    def test_regrouping_previous_claims_does_not_supply_a_fresh_domain(self):
        self.promote()
        cases = read_json(SEED)["cases"]
        pooled = {"id": "combined", "domain": "different-name", "claims": [], "expected": {}}
        for case in cases:
            pooled["claims"].extend(case["claims"])
            pooled["expected"].update(case["expected"])
        packet = {"revision": "regrouped", "cases": [pooled]}
        self.assertIn("claim", self.refused(self.trial_file("regrouped.json", packet), SEED))

    def test_matching_domain_is_refused_even_when_cases_are_fresh(self):
        self.promote()
        changed = read_json(FOLLOWUP)
        for case in changed["cases"]:
            case["domain"] = "supplier-delivery"
        self.assertIn("domain", self.refused(self.trial_file("same-domain.json", changed), SEED))

    def test_prior_no_gain_closes_the_local_loop(self):
        self.promote()
        neutral = read_json(SEED)
        neutral["cases"] = [
            case for case in neutral["cases"] if case["id"] == "supplier-separate-attributes"
        ]
        prior = self.trial_file("neutral.json", neutral)
        code, out, err = self.transfer(prior)
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out)["recommendation"], "no_gain")
        self.assertIn("prior trial did not earn", self.refused(FOLLOWUP, prior))

    def test_linked_receipt_replays_exactly_without_writing_the_candidate_tree(self):
        self.promote()
        snapshot = {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        code, out, err = self.transfer(SEED)
        self.assertEqual(code, 0, err)
        seed_result = json.loads(out)
        self.assertEqual(seed_result["trial_sha256"], sha256_json(read_json(SEED)))
        result = self.transfer(FOLLOWUP, SEED)
        code, out, err = result
        self.assertEqual(code, 0, err)
        self.assertEqual(err, "")
        self.assertEqual(result, self.transfer(FOLLOWUP, SEED))
        comparison = json.loads(out)
        self.assertEqual(comparison, read_json(EXAMPLE / "transfer-receipt.json"))
        self.assertEqual(comparison["trial_sha256"], sha256_json(read_json(FOLLOWUP)))
        payload = {key: value for key, value in comparison.items() if key != "receipt_sha256"}
        self.assertEqual(comparison["receipt_sha256"], sha256_json(payload))
        self.assertEqual(comparison["scope"], "synthetic_decision_brief_fixture")
        self.assertEqual(comparison["recommendation"], "seek_independent_trial")
        self.assertEqual(comparison["authority_effect"], "none")
        self.assertFalse(comparison["runtime_loadable"])
        self.assertIsNone(comparison["metrics"]["human_effort_minutes"])
        previous = comparison["previous_trial"]
        for field in ("receipt_sha256", "trial_sha256", "metrics", "revision", "recommendation"):
            self.assertEqual(previous[field], seed_result[field], field)
        self.assertEqual(snapshot, {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()})


if __name__ == "__main__":
    unittest.main()
