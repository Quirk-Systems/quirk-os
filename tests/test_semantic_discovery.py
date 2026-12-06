from __future__ import annotations

import copy
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from sync_control_plane.semantic_discovery import discover, load_catalog, validate_catalog


class SemanticDiscoveryTests(unittest.TestCase):
    def setUp(self):
        self.raw = (ROOT / "evals/sync-control-plane/semantic-discovery-trial.json").read_bytes()
        self.pin = hashlib.sha256(self.raw).hexdigest()
        self.catalog = load_catalog(self.raw, trusted_sha256=self.pin)

    def query(self, index=0, *, raw=None, pin=None, **overrides):
        target = self.catalog["mappings"][index]["target"]
        args = {key: target[key] for key in
                ("domain", "taxonomy_id", "taxonomy_version", "category_id")}
        args.update(purpose="semantic-review", audience="internal-reviewer")
        args.update(overrides)
        return discover(self.raw if raw is None else raw,
                        trusted_sha256=self.pin if pin is None else pin, **args)

    def changed(self, change):
        candidate = copy.deepcopy(self.catalog)
        change(candidate)
        return candidate

    def test_register_and_discover_three_independent_candidate_taxonomies(self):
        self.assertEqual(1, len(validate_catalog(self.catalog)))
        self.assertEqual(3, len({m["target"]["taxonomy_id"] for m in self.catalog["mappings"]}))
        for i in range(3):
            with self.subTest(mapping=i):
                result, = self.query(i)
                self.assertEqual(self.catalog["records"][0], result["source"])
                self.assertEqual(self.catalog["mappings"][i], result["mapping"])
                self.assertEqual("none", result["authority_effect"])
                self.assertEqual("requires_review", result["applicability"])

    def test_restrictions_do_not_cross_product_or_disappear(self):
        for overrides in ({"purpose": "execute"}, {"audience": "public"},
                          {"domain": "plugin"}, {"taxonomy_version": "future"}):
            self.assertEqual([], self.query(**overrides))
        altered = self.changed(lambda c: c["records"][0].update(restrictions=[]))
        raw = json.dumps(altered).encode()
        self.assertEqual([], self.query(raw=raw, pin=hashlib.sha256(raw).hexdigest()))

    def test_mapping_cannot_add_grant_or_override_source_uncertainty(self):
        for field, value in (("authority_effect", "execute"), ("restrictions", []),
                             ("source_uncertainty", "certain"), ("status", "active")):
            altered = self.changed(lambda c: c["mappings"][0].update({field: value}))
            with self.subTest(field=field), self.assertRaises(ValueError):
                validate_catalog(altered)

    def test_required_source_fields_cannot_be_omitted(self):
        for field in ("meaning", "provenance", "restrictions", "uncertainty",
                      "evidence", "applicability"):
            altered = self.changed(lambda c: c["records"][0].pop(field))
            with self.subTest(field=field), self.assertRaises(ValueError):
                validate_catalog(altered)

    def test_false_equivalence_is_rejected(self):
        altered = self.changed(lambda c: c["mappings"][0].update(relation="equivalent"))
        with self.assertRaisesRegex(ValueError, "equivalence"):
            validate_catalog(altered)

    def test_conditional_relation_requires_conditions(self):
        altered = self.changed(lambda c: c["mappings"][0].update(
            relation="conditional", conditions=[]))
        with self.assertRaisesRegex(ValueError, "conditions"):
            validate_catalog(altered)

    def test_incompatible_or_unresolved_cannot_be_used_as_candidates(self):
        for relation in ("incompatible", "unresolved"):
            altered = self.changed(lambda c: c["mappings"][0].update(relation=relation))
            raw = json.dumps(altered).encode()
            result, = self.query(raw=raw, pin=hashlib.sha256(raw).hexdigest())
            self.assertEqual("hold", result["disposition"])
            self.assertEqual("none", result["authority_effect"])

    def test_duplicate_and_version_conflicts_rejected(self):
        changes = (
            lambda c: c["records"].append(copy.deepcopy(c["records"][0])),
            lambda c: c["mappings"].append(copy.deepcopy(c["mappings"][0])),
            lambda c: c["mappings"][0].update(source_version="unknown"),
            lambda c: c["mappings"].append(dict(c["mappings"][0], mapping_id="new")),
        )
        for change in changes:
            with self.subTest(change=change), self.assertRaises(ValueError):
                validate_catalog(self.changed(change))

    def test_digest_tampering_and_missing_pin_rejected(self):
        for raw, pin in ((self.raw + b" ", self.pin), (self.raw, ""),
                         (self.raw, "0" * 64)):
            with self.assertRaisesRegex(ValueError, "digest"):
                self.query(raw=raw, pin=pin)

    def test_duplicate_json_key_rejected_even_with_valid_pin(self):
        raw = b'{"schema_version":"semantic-discovery.v1",' + self.raw.lstrip()[1:]
        with self.assertRaisesRegex(ValueError, "duplicate"):
            load_catalog(raw, trusted_sha256=hashlib.sha256(raw).hexdigest())

    def test_disappearance_and_independent_readability(self):
        # Simulated disappearance: no source application, network, or adapter
        # is invoked. A copied catalog and independently retained pin suffice.
        with tempfile.TemporaryDirectory() as tmp:
            exported = Path(tmp) / "catalog.json"
            exported.write_bytes(self.raw)
            raw = exported.read_bytes()
            offline_source = json.loads(raw)["records"][0]
            self.assertEqual(self.catalog["records"][0], offline_source)
            result, = self.query(1, raw=raw)
            self.assertEqual(offline_source, result["source"])
            self.assertEqual("analogous", result["mapping"]["relation"])

    def test_returned_record_mutation_does_not_rewrite_source(self):
        result, = self.query()
        result["source"]["meaning"] = "changed"
        again, = self.query()
        self.assertEqual(self.catalog["records"][0], again["source"])

    def test_commerce_application_is_descriptive_not_authorization(self):
        result, = self.query(1)
        self.assertIn("refund authorization", result["mapping"]["target"]["definition"])
        self.assertEqual("candidate", result["disposition"])
        self.assertEqual("none", result["authority_effect"])
        self.assertEqual("requires_review", result["applicability"])


if __name__ == "__main__":
    unittest.main()
