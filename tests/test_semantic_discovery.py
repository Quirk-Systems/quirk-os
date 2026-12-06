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

from sync_control_plane.semantic_discovery import (
    composition_candidates, discover, discover_federated, export_for_scope,
    extend_catalog, load_catalog, taxonomy_successor_proposal, validate_catalog,
)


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
        altered = self.changed(lambda c: c["records"][0]["restrictions"].update(scopes=[]))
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
                      "evidence", "applicability", "ownership"):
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


    def scope_query(self, index=0):
        target = self.catalog["mappings"][index]["target"]
        return {**{key: target[key] for key in (
            "domain", "taxonomy_id", "taxonomy_version", "category_id")},
            "purpose": "semantic-review", "audience": "internal-reviewer"}

    def test_ownership_unknown_and_obligations_preserved(self):
        result, = self.query()
        self.assertEqual({"status": "unverified", "refs": []}, result["source"]["ownership"])
        self.assertEqual(self.catalog["records"][0]["restrictions"]["obligations"],
                         result["source"]["restrictions"]["obligations"])
        changed = self.changed(lambda c: c["records"][0]["ownership"].update(status="verified"))
        with self.assertRaises(ValueError):
            validate_catalog(changed)

    def test_append_only_version_preserves_historical_meaning(self):
        successor = dict(self.catalog["records"][0], version="0.2.1",
                         meaning="A proposed refinement.")
        updated = extend_catalog(self.raw, trusted_sha256=self.pin, records=[successor])
        parsed = load_catalog(updated, trusted_sha256=hashlib.sha256(updated).hexdigest())
        self.assertEqual(self.catalog["records"][0], parsed["records"][0])
        self.assertEqual(successor, parsed["records"][1])
        self.assertEqual(self.catalog, load_catalog(self.raw, trusted_sha256=self.pin))
        with self.assertRaises(ValueError):
            extend_catalog(self.raw, trusted_sha256=self.pin, records=[self.catalog["records"][0]])

    def test_selective_export_is_independently_readable_and_preserves_scope(self):
        exported, receipt = export_for_scope(self.raw, trusted_sha256=self.pin, **self.scope_query(1))
        parsed = load_catalog(exported, trusted_sha256=receipt["export_sha256"])
        self.assertEqual(self.catalog["records"], parsed["records"])
        self.assertEqual([self.catalog["mappings"][1]], parsed["mappings"])
        self.assertEqual(self.pin, receipt["source_catalog_sha256"])
        self.assertEqual("none", receipt["authority_effect"])
        self.assertEqual([], self.query(0, raw=exported, pin=receipt["export_sha256"]))
        self.assertEqual(self.catalog["records"][0], self.query(
            1, raw=exported, pin=receipt["export_sha256"])[0]["source"])

    def test_denied_export_contains_no_sources_or_mappings(self):
        exported, receipt = export_for_scope(
            self.raw, trusted_sha256=self.pin, **dict(self.scope_query(), audience="public"))
        parsed = load_catalog(exported, trusted_sha256=receipt["export_sha256"])
        self.assertEqual([], parsed["records"])
        self.assertEqual([], parsed["mappings"])

    def test_federated_dedup_preserves_all_catalog_pins(self):
        other = json.dumps(self.catalog, indent=4).encode()
        other_pin = hashlib.sha256(other).hexdigest()
        result, = discover_federated([(self.raw, self.pin), (other, other_pin)], **self.scope_query())
        self.assertEqual(sorted([self.pin, other_pin]), result["catalog_sha256s"])
        self.assertEqual(self.catalog["records"][0], result["source"])
        self.assertEqual("none", result["authority_effect"])

    def test_federated_restriction_conflict_holds_even_if_hidden(self):
        changed = self.changed(lambda c: c["records"][0]["restrictions"].update(scopes=[]))
        other = json.dumps(changed).encode()
        with self.assertRaisesRegex(ValueError, "source conflict"):
            discover_federated([(self.raw, self.pin), (other, hashlib.sha256(other).hexdigest())],
                               **self.scope_query())

    def test_federated_mapping_conflict_holds(self):
        changed = self.changed(lambda c: c["mappings"][0].update(relation="incompatible"))
        other = json.dumps(changed).encode()
        with self.assertRaisesRegex(ValueError, "mapping conflict"):
            discover_federated([(self.raw, self.pin), (other, hashlib.sha256(other).hexdigest())],
                               **self.scope_query())

    def test_composition_is_a_review_candidate_never_authority(self):
        candidate = self.changed(lambda c: c["mappings"][0].update(relation="composable"))
        second = dict(candidate["records"][0], object_key="test.second")
        candidate["records"].append(second)
        candidate["mappings"].append(dict(candidate["mappings"][0],
                                          mapping_id="mapping.test.second", object_key="test.second"))
        raw = json.dumps(candidate).encode()
        pair, = composition_candidates([(raw, hashlib.sha256(raw).hexdigest())],
                                       **self.scope_query())
        self.assertEqual("requires_composition_review", pair["disposition"])
        self.assertEqual("none", pair["authority_effect"])
        self.assertEqual(2, len(pair["inputs"]))
        self.assertEqual([], composition_candidates([(self.raw, self.pin)], **self.scope_query()))


    def test_taxonomy_conflicting_category_definitions_rejected(self):
        altered = self.changed(lambda c: c["records"].append(dict(c["records"][0], object_key="test.other")))
        new = copy.deepcopy(altered["mappings"][0])
        new.update(mapping_id="mapping.other", object_key="test.other")
        new["target"]["definition"] = "Contradictory interpretation."
        altered["mappings"].append(new)
        with self.assertRaisesRegex(ValueError, "conflicting taxonomy category"):
            validate_catalog(altered)

    def test_federated_category_conflict_rejected(self):
        other = self.changed(lambda c: c["records"][0].update(object_key="test.other"))
        for mapping in other["mappings"]:
            mapping["object_key"] = "test.other"
            mapping["mapping_id"] += ".other"
        other["mappings"][0]["target"]["definition"] = "Contradictory interpretation."
        raw = json.dumps(other).encode()
        with self.assertRaisesRegex(ValueError, "taxonomy category conflict"):
            discover_federated([(self.raw, self.pin), (raw, hashlib.sha256(raw).hexdigest())],
                               **self.scope_query())

    def test_explicit_taxonomy_successor_keeps_history_and_does_not_redirect(self):
        new = copy.deepcopy(self.catalog["mappings"][0])
        new["mapping_id"] = "mapping.successor"
        new["target"]["taxonomy_version"] = "trial-2"
        new["target"]["category_id"] = "reviewed-label"
        raw = extend_catalog(self.raw, trusted_sha256=self.pin, mappings=[new])
        pin = hashlib.sha256(raw).hexdigest()
        proposal = taxonomy_successor_proposal(raw, trusted_sha256=pin,
            old_mapping_id=self.catalog["mappings"][0]["mapping_id"], new_mapping_id=new["mapping_id"])
        self.assertEqual("requires_redirect_review", proposal["disposition"])
        self.assertEqual("none", proposal["authority_effect"])
        self.assertFalse(proposal["automatic_redirect"])
        self.assertEqual(self.catalog["mappings"][0], proposal["previous"]["mapping"])
        result, = self.query(raw=raw, pin=pin)
        self.assertEqual(self.catalog["mappings"][0], result["mapping"])
        with self.assertRaises(ValueError):
            taxonomy_successor_proposal(raw, trusted_sha256=pin,
                old_mapping_id=new["mapping_id"], new_mapping_id=new["mapping_id"])


if __name__ == "__main__":
    unittest.main()
