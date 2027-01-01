import copy
import hashlib
import json
import sys
import unittest
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from sync_control_plane.semantic_adoption import (
    build_authority_trial, inspect_sources, read_from_checkouts, verify_observation,
)


class SemanticAdoptionTests(unittest.TestCase):
    def setUp(self):
        self.locks = json.loads((ROOT / "evals/sync-control-plane/semantic-source-locks.json").read_text())["sources"]
        self.reader = read_from_checkouts({"Quirk-Systems/quirk-os": ROOT})

    def test_eight_domains_and_core_have_pinned_observations(self):
        self.assertEqual({"application", "agent", "skill", "plugin", "service",
                          "framework", "resource", "experience", "core"},
                         {lock["domain"] for lock in self.locks})
        held = inspect_sources(self.locks, lambda *_: b"missing")
        self.assertEqual(10, len(held))
        self.assertTrue(all(x["disposition"] == "hold_source_unverified" for x in held))

    def test_actual_local_agent_and_skill_registry_blobs(self):
        local = [lock for lock in self.locks if lock["repository"] == "Quirk-Systems/quirk-os"]
        for lock in local:
            with self.subTest(domain=lock["domain"]):
                raw = self.reader(lock["repository"], lock["commit"], lock["path"])
                evidence = verify_observation(lock, raw)
                self.assertEqual("observed_not_admitted", evidence["disposition"])
                self.assertEqual("none", evidence["authority_effect"])
                with self.assertRaises(ValueError):
                    verify_observation(lock, raw + b"\n")

    def test_scope_and_pointer_tampering_rejected(self):
        lock = copy.deepcopy(next(x for x in self.locks if x["domain"] == "agent"))
        raw = self.reader(lock["repository"], lock["commit"], lock["path"])
        for field, val in (("path", "../secrets"), ("expected", "active"),
                           ("pointer", "/agents/00/status"), ("commit", "main")):
            with self.subTest(field=field), self.assertRaises(ValueError):
                verify_observation(dict(lock, **{field: val}), raw)

    def test_partial_checkout_does_not_fabricate_cross_domain_trial(self):
        with self.assertRaisesRegex(ValueError, "requires all four"):
            build_authority_trial(self.locks, self.reader)

    def test_all_four_candidate_transfer_in_fixture_only(self):
        # Synthetic source bytes prove the deterministic constructor, not the
        # external repositories or their actual policy status.
        required = [x for x in self.locks if x["domain"] in ("core", "agent", "skill")
                    or x["expected"].startswith("A handle is display")]
        sources = {}
        for lock in required:
            raw = lock["expected"].encode()
            lock["pointer"] = None
            lock["blob_sha"] = hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()
            sources[(lock["repository"], lock["commit"], lock["path"])] = raw
        catalog = json.loads(build_authority_trial(required, lambda *key: sources[key]))
        self.assertEqual(1, len(catalog["records"]))
        self.assertEqual({"application", "agent", "skill"},
                         {m["target"]["domain"] for m in catalog["mappings"]})
        self.assertTrue(all(m["relation"] == "analogous" for m in catalog["mappings"]))
        self.assertEqual("unverified", catalog["records"][0]["ownership"]["status"])

    def test_actual_pinned_source_trial_and_offline_replay(self):
        from sync_control_plane.semantic_discovery import discover
        snapshots = ROOT / "evals/sync-control-plane/semantic-source-snapshots"
        index = json.loads((snapshots / "index.json").read_text())
        external = {(x["repository"], x["commit"], x["path"]): snapshots / x["fixture"]
                    for x in index["sources"]}
        def read(repository, commit, path):
            key = (repository, commit, path)
            return external[key].read_bytes() if key in external else self.reader(*key)
        observations = inspect_sources(self.locks, read)
        self.assertEqual(10, len(observations))
        self.assertTrue(all(x["disposition"] == "observed_not_admitted" for x in observations),
                        observations)
        raw = build_authority_trial(self.locks, read)
        pin = hashlib.sha256(raw).hexdigest()
        catalog = json.loads(raw)
        self.assertEqual("capability_never_implies_authority", catalog["records"][0]["meaning"])
        # Offline disappearance simulation: only the portable catalog is copied
        # into the isolated consumer directory. No reader, Git or external
        # source is passed to the discovery function.
        with tempfile.TemporaryDirectory() as directory:
            portable = Path(directory) / "portable.json"
            portable.write_bytes(raw)
            for mapping in catalog["mappings"]:
                target = mapping["target"]
                query = {k: target[k] for k in (
                    "domain", "taxonomy_id", "taxonomy_version", "category_id")}
                result, = discover(portable.read_bytes(), trusted_sha256=pin,
                    purpose="semantic-review", audience="internal-reviewer", **query)
                self.assertEqual(catalog["records"][0], result["source"])
                self.assertEqual(mapping, result["mapping"])
                self.assertEqual("none", result["authority_effect"])
