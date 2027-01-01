import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from validate_creative_package import digest, inspect_package


class CreativePackageTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        (self.root / "source.usda").write_text('#usda 1.0\ndef Xform "Test" {}\n')
        (self.root / "runtime.gltf").write_text('{"asset":{"version":"2.0"},"scenes":[{"nodes":[0]}],"nodes":[{"name":"Test"}],"scene":0}')
        obs = lambda: {"status": "preserved", "reason": "synthetic assertion", "evidence_ref": "synthetic:unresolved"}
        self.manifest = {
            "schema_version": "creative-package.candidate.v0.1", "creative_id": "creative.synthetic",
            "revision": "fixture-1", "owner_ref": "synthetic", "authority_effect": "none",
            "rights": {"status": "clear", "provenance_refs": ["synthetic:unresolved"]},
            "files": [{"path": p, "role": role, "digest": digest(self.root / p)} for p, role in
                      [("source.usda", "source"), ("runtime.gltf", "runtime")]],
            "protected_choices": [{"id": "refusal", "statement": "Stillness is permitted."}],
            "targets": [{"id": "web", "format": "gltf", "artifact_path": "runtime.gltf",
                         "dimensions": {k: obs() for k in ("asset", "composition", "behavior", "expression", "intent", "capability")},
                         "choices": {"refusal": obs()}}]}

    def check(self):
        (self.root / "manifest.json").write_text(json.dumps(self.manifest))
        result = inspect_package(self.root)
        self.assertEqual(result["authority_effect"], "none")
        self.assertEqual(result["semantic_verification"], "not_run")
        return result

    def test_valid_never_authorizes(self):
        self.assertEqual(self.check()["review_disposition"], "REVIEW_REQUIRED")

    def test_tamper(self):
        (self.root / "runtime.gltf").write_text("changed")
        self.assertEqual(self.check()["structural_status"], "invalid")

    def test_missing_file(self):
        (self.root / "runtime.gltf").unlink()
        self.assertEqual(self.check()["review_disposition"], "HOLD")

    def test_traversal(self):
        self.manifest["files"][0]["path"] = "../source.usda"
        self.assertEqual(self.check()["structural_status"], "invalid")

    def test_symlink(self):
        path = self.root / "runtime.gltf"
        path.unlink()
        path.symlink_to(self.root / "source.usda")
        self.assertEqual(self.check()["structural_status"], "invalid")

    def test_authority_injection(self):
        self.manifest["authority_effect"] = "publish"
        self.assertEqual(self.check()["structural_status"], "invalid")

    def test_rights_unknown(self):
        self.manifest["rights"]["status"] = "unclear"
        self.assertEqual(self.check()["review_disposition"], "HOLD")

    def test_choice_omission(self):
        self.manifest["targets"][0]["choices"] = {}
        self.assertEqual(self.check()["structural_status"], "invalid")

    def test_choice_lost(self):
        self.manifest["targets"][0]["choices"]["refusal"]["status"] = "lost"
        self.assertEqual(self.check()["review_disposition"], "HOLD")

    def test_dimension_omission(self):
        del self.manifest["targets"][0]["dimensions"]["behavior"]
        self.assertEqual(self.check()["structural_status"], "invalid")

    def test_loss_disclosed(self):
        self.manifest["targets"][0]["dimensions"]["composition"]["status"] = "lost"
        result = self.check()
        self.assertEqual(result["review_disposition"], "REVIEW_REQUIRED")
        self.assertEqual(result["declared_losses"][0]["id"], "composition")

    def test_unverified_dimension(self):
        self.manifest["targets"][0]["dimensions"]["behavior"]["status"] = "unverified"
        self.assertEqual(self.check()["review_disposition"], "HOLD")

    def test_duplicate_key(self):
        (self.root / "manifest.json").write_text('{"authority_effect":"publish","authority_effect":"none"}')
        self.assertEqual(inspect_package(self.root)["structural_status"], "invalid")

    def test_unlisted_target(self):
        self.manifest["targets"][0]["artifact_path"] = "other.gltf"
        self.assertEqual(self.check()["structural_status"], "invalid")

    def test_preserved_without_evidence(self):
        del self.manifest["targets"][0]["choices"]["refusal"]["evidence_ref"]
        self.assertEqual(self.check()["review_disposition"], "HOLD")


if __name__ == "__main__":
    unittest.main()
