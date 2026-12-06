import hashlib
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from sync_control_plane.semantic_host import DiscoveryDenied, SemanticHost


class SemanticHostTests(unittest.TestCase):
    def setUp(self):
        self.raw = (ROOT / "evals/sync-control-plane/semantic-discovery-trial.json").read_bytes()
        self.query = {"domain": "agent", "purpose": "semantic-review",
                      "audience": "internal-reviewer", "taxonomy_id": "agent-control",
                      "taxonomy_version": "trial-1", "category_id": "label-routing"}
        self.bindings = []
        self.live = True

    def auth(self, binding):
        self.bindings.append(binding)
        return self.live and binding["principal"] == "human.reviewer" and binding["query"] == self.query

    def host(self, **kwargs):
        return SemanticHost(catalogs=[(self.raw, hashlib.sha256(self.raw).hexdigest())], **kwargs)

    def trusted(self, **kwargs):
        return self.host(authenticate=lambda credential: "human.reviewer" if credential == "valid" else None,
                         authorize=self.auth, **kwargs)

    def test_no_provider_or_unauthenticated_actor_denied(self):
        for host in (self.host(), self.trusted()):
            with self.assertRaises(DiscoveryDenied):
                host.discover("invalid", self.query)

    def test_request_cannot_supply_actor_or_callback(self):
        for extra in ({"principal": "human.owner"}, {"authorize": True}):
            with self.assertRaises(DiscoveryDenied):
                self.trusted().discover("valid", dict(self.query, **extra))

    def test_scope_and_exact_result_authorization(self):
        host = self.trusted()
        result, = host.discover("valid", self.query)
        self.assertEqual("unreviewed", result["mapping_review"])
        self.assertEqual("none", result["authority_effect"])
        self.assertNotIn("result_digest", self.bindings[0])
        self.assertRegex(self.bindings[1]["result_digest"], r"^[0-9a-f]{64}$")
        with self.assertRaises(DiscoveryDenied):
            host.discover("valid", dict(self.query, purpose="execute"))

    def test_result_denied_even_after_query_allowed(self):
        host = self.host(authenticate=lambda _: "human.reviewer",
                         authorize=lambda b: "result_digest" not in b)
        with self.assertRaises(DiscoveryDenied):
            host.discover("valid", self.query)

    def test_revocation_is_not_cached(self):
        host = self.trusted()
        host.discover("valid", self.query)
        self.live = False
        with self.assertRaises(DiscoveryDenied):
            host.discover("valid", self.query)

    def test_export_requires_independent_mapping_review(self):
        with self.assertRaises(DiscoveryDenied):
            self.trusted().export("valid", self.query)
        seen = []
        raw, receipt = self.trusted(review_resolver=lambda b: seen.append(b) or True).export("valid", self.query)
        self.assertEqual(hashlib.sha256(raw).hexdigest(), receipt["export_sha256"])
        self.assertEqual("none", receipt["authority_effect"])
        self.assertEqual("export_internal", self.bindings[-1]["action"])
        self.assertEqual(receipt["export_sha256"], self.bindings[-1]["export_sha256"])
        self.assertRegex(seen[0]["mapping_digest"], r"^[0-9a-f]{64}$")

    def test_external_export_unknown_rights_denied_even_with_callback(self):
        with self.assertRaisesRegex(DiscoveryDenied, "rights"):
            self.trusted(review_resolver=lambda _: True,
                         external_disclosure=lambda _: True).export("valid", self.query, external=True, destination="approved-recipient")

    def test_external_export_needs_exact_content_disclosure_decision(self):
        c = json.loads(self.raw)
        c["records"][0]["ownership"] = {"status": "verified", "refs": ["synthetic:rights"]}
        self.raw = json.dumps(c).encode()
        with self.assertRaises(DiscoveryDenied):
            self.trusted(review_resolver=lambda _: True).export("valid", self.query, external=True, destination="approved-recipient")
        seen = []
        raw, receipt = self.trusted(review_resolver=lambda _: True,
            external_disclosure=lambda b: seen.append(b) or True).export("valid", self.query, external=True, destination="approved-recipient")
        self.assertEqual(raw, seen[0]["export_bytes"])
        self.assertEqual(receipt, seen[0]["receipt"])
        self.assertEqual(receipt["export_sha256"], seen[0]["export_sha256"])

    def test_callback_exception_or_truthy_nonboolean_fails_closed(self):
        for decision in (lambda _: 1, lambda _: (_ for _ in ()).throw(RuntimeError("private"))):
            host = self.host(authenticate=lambda _: "human.reviewer", authorize=decision)
            with self.assertRaisesRegex(DiscoveryDenied, "authorization required"):
                host.discover("valid", self.query)

    def test_external_destination_cannot_be_omitted_or_changed(self):
        with self.assertRaisesRegex(DiscoveryDenied, "destination"):
            self.trusted().export("valid", self.query, external=True)
        host = self.host(authenticate=lambda _: "human.reviewer",
                         authorize=lambda b: b.get("destination") in (None, "allowed"))
        with self.assertRaisesRegex(DiscoveryDenied, "destination"):
            host.export("valid", self.query, external=True, destination="other")
