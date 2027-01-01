"""Revision-scoped comparisons on a pinned public probe and synthetic controls."""

import copy
import io
import json
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples" / "distill-loop"
PROBE = EXAMPLE / "transfer-revision-probe.json"
sys.path.insert(0, str(ROOT / "scripts"))

from distill_loop.__main__ import main  # noqa: E402
from distill_loop.revision_scope import prepare_revision_trial  # noqa: E402
from distill_loop.transfer import compare_transfer  # noqa: E402


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


class RevisionTests(unittest.TestCase):
    def setUp(self):
        self.packet = read_json(PROBE)
        self.case = self.packet["cases"][0]
        context = read_json(EXAMPLE / "expected-after-promotion" / "next-run-context.json")
        self.source, = context["context_sources"]
        self.manifest = read_json(EXAMPLE / "expected" / self.source["manifest_path"])

    def compare(self, scoped):
        trial, provenance = prepare_revision_trial(self.packet, scoped=scoped)
        result = compare_transfer(source=self.source, manifest=self.manifest, trial=trial)
        return result["cases"][0], provenance["cases"][0]

    def test_existing_method_conflates_revisions_and_repair_pins_the_answer(self):
        before, _ = self.compare(False)
        after, provenance = self.compare(True)
        key = "engines.node"
        self.assertEqual(before["correctness"][key], {"baseline": True, "candidate": False})
        self.assertEqual(before["candidate"][key]["state"], "conflict")
        self.assertEqual(after["correctness"][key], {"baseline": True, "candidate": True})
        self.assertEqual(after["candidate"][key], self.case["expected"][key])
        prefix = "https://github.com/Quirk-Systems/project-scaffold/blob"
        for group, claim in zip(("included_sources", "excluded_sources"), self.case["claims"]):
            locator = f"{prefix}/{claim['revision']}/package.json#L106"
            self.assertEqual(provenance[group], [{"id": claim["id"], "url": locator}])

    def test_input_order_changes_the_baseline_but_cannot_change_revision_scope(self):
        self.case["claims"].reverse()
        before, _ = self.compare(False)
        after, _ = self.compare(True)
        self.assertEqual(before["correctness"]["engines.node"], {"baseline": False, "candidate": False})
        self.assertEqual(after["correctness"]["engines.node"], {"baseline": True, "candidate": True})

    def test_scope_preserves_disagreements_at_the_target_revision(self):
        # Synthetic control confined to this test; no assertion about a live repository.
        target = self.case["claims"][0]
        other = {**target, "id": "other", "value": "another range", "path": "example.json"}
        self.case["claims"].append(other)
        expected = {
            "state": "conflict",
            "values": [target["value"], other["value"]],
            "sources": ["other", target["id"]],
        }
        self.case["expected"]["engines.node"] = expected
        after, _ = self.compare(True)
        self.assertEqual(after["candidate"]["engines.node"], expected)
        self.assertEqual(after["correctness"]["engines.node"], {"baseline": False, "candidate": True})

    def test_absent_target_revision_and_out_of_scope_oracle_are_refused(self):
        target, prior = self.case["claims"]
        self.case["claims"] = [prior]
        with self.assertRaises(ValueError):
            prepare_revision_trial(self.packet, scoped=True)
        self.case["claims"] = [target, prior]
        self.case["expected"]["engines.node"] = {
            "state": "agreed", "values": [prior["value"]], "sources": [prior["id"]],
        }
        with self.assertRaises(ValueError):
            prepare_revision_trial(self.packet, scoped=True)

    def test_invalid_citations_are_rejected_even_if_the_source_will_be_excluded(self):
        for field, value in (("revision", "main"), ("path", "../package.json"), ("line", True), ("line", 0)):
            with self.subTest(field=field, value=value):
                packet = copy.deepcopy(self.packet)
                packet["cases"][0]["claims"][1][field] = value
                with self.assertRaises(ValueError):
                    prepare_revision_trial(packet, scoped=True)
        self.packet["repository"] = "https://example.test/owner/repo"
        with self.assertRaises(ValueError):
            prepare_revision_trial(self.packet, scoped=True)

    def test_public_probe_cli_reproduces_the_failure_and_repairs_it_once(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            # Together these committed trees reconstruct the reviewed example export.
            shutil.copytree(EXAMPLE / "expected", root, dirs_exist_ok=True)
            shutil.copytree(EXAMPLE / "expected-after-promotion", root, dirs_exist_ok=True)
            args = ["revision-trial", "--candidate", self.source["candidate_id"], "--root", str(root), "--trial"]
            out, err = io.StringIO(), io.StringIO()
            with redirect_stdout(out), redirect_stderr(err):
                code = main([*args, str(PROBE)])
            self.assertEqual(code, 0, err.getvalue())
            result = json.loads(out.getvalue())
            golden = json.loads((EXAMPLE / "transfer-revision-receipt.json").read_text(encoding="utf-8"))
            self.assertEqual(result, golden)
            self.assertEqual(result["repair_decision"], "fixed_on_this_probe")
            self.assertEqual(result["before"]["metrics"]["candidate_passes"], 0)
            self.assertEqual(result["after"]["metrics"]["candidate_passes"], 1)
            self.assertEqual(result["authority_effect"], "none")
            self.assertEqual(set(result["provenance"]), {"before", "after"})

            self.case["claims"] = self.case["claims"][:1]
            clean = root / "target-only.json"
            clean.write_text(json.dumps(self.packet), encoding="utf-8")
            out, err = io.StringIO(), io.StringIO()
            with redirect_stdout(out), redirect_stderr(err):
                code = main([*args, str(clean)])
            self.assertEqual(code, 0, err.getvalue())
            self.assertEqual(json.loads(out.getvalue())["repair_decision"], "no_reproduced_repair")


if __name__ == "__main__":
    unittest.main()
