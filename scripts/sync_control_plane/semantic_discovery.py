"""Candidate semantic discovery; labels describe, policies decide.

Only an authorized host may load a private catalog and supply its independently
pinned digest and caller context. This module authenticates neither callers nor
source assertions, grants no authority, and performs no external writes.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import re

from .content import strict_json_loads

DOMAINS = frozenset(("application", "agent", "skill", "plugin", "service",
                     "framework", "resource", "experience"))
RELATIONS = frozenset(("equivalent", "broader", "narrower", "analogous",
                       "composable", "conditional", "incompatible", "unresolved"))
SOURCE_FIELDS = {"object_key", "version", "origin", "meaning", "provenance",
                 "restrictions", "uncertainty", "evidence", "applicability", "ownership"}
MAPPING_FIELDS = {"mapping_id", "object_key", "source_version", "target",
                  "relation", "rationale", "uncertainty", "conditions", "evidence"}
TARGET_FIELDS = {"domain", "taxonomy_id", "taxonomy_version", "category_id",
                 "definition"}
CONTEXT_FIELDS = {"domain", "purpose", "audience"}


def _shape(value, fields):
    if type(value) is not dict or set(value) != fields:
        raise ValueError("unexpected or missing fields")


def _text(value):
    if type(value) is not str or not value.strip() or value != value.strip():
        raise ValueError("expected nonempty trimmed string")


def _texts(values, *, required=True):
    if type(values) is not list or (required and not values):
        raise ValueError("expected text list")
    for value in values:
        _text(value)
    if len(set(values)) != len(values):
        raise ValueError("duplicate text values")


def _target(value):
    _shape(value, TARGET_FIELDS)
    for item in value.values():
        _text(item)
    if value["domain"] not in DOMAINS:
        raise ValueError("unknown domain")


def _context(value):
    _shape(value, CONTEXT_FIELDS)
    for item in value.values():
        _text(item)
    if value["domain"] not in DOMAINS:
        raise ValueError("unknown domain")


def validate_catalog(catalog):
    _shape(catalog, {"schema_version", "records", "mappings"})
    if catalog["schema_version"] != "semantic-discovery.v1":
        raise ValueError("unsupported version")
    records, mappings = catalog["records"], catalog["mappings"]
    if type(records) is not list or type(mappings) is not list:
        raise ValueError("expected record and mapping lists")
    by_key = {}
    category_definitions = {}

    def register_category(target):
        key = tuple(target[k] for k in ("domain", "taxonomy_id", "taxonomy_version", "category_id"))
        if key in category_definitions and category_definitions[key] != target["definition"]:
            raise ValueError("conflicting taxonomy category definition")
        category_definitions[key] = target["definition"]
    for record in records:
        _shape(record, SOURCE_FIELDS)
        for field in ("object_key", "version", "meaning", "uncertainty"):
            _text(record[field])
        _target(record["origin"])
        register_category(record["origin"])
        for field in ("provenance", "evidence", "applicability"):
            _texts(record[field])
        ownership = record["ownership"]
        _shape(ownership, {"status", "refs"})
        if ownership["status"] not in ("unverified", "asserted", "verified"):
            raise ValueError("unknown ownership status")
        _texts(ownership["refs"], required=ownership["status"] != "unverified")
        restrictions = record["restrictions"]
        _shape(restrictions, {"scopes", "obligations"})
        _texts(restrictions["obligations"])
        scopes = restrictions["scopes"]
        if type(scopes) is not list:
            raise ValueError("invalid restriction scopes")
        seen = set()
        for scope in scopes:
            _context(scope)
            key = tuple(scope[k] for k in ("domain", "purpose", "audience"))
            if key in seen:
                raise ValueError("duplicate restriction scope")
            seen.add(key)
        key = (record["object_key"], record["version"])
        if key in by_key:
            raise ValueError("duplicate source identity/version")
        by_key[key] = record
    ids, bindings = set(), set()
    for mapping in mappings:
        _shape(mapping, MAPPING_FIELDS)
        for field in ("mapping_id", "object_key", "source_version", "relation",
                      "rationale", "uncertainty"):
            _text(mapping[field])
        _target(mapping["target"])
        register_category(mapping["target"])
        _texts(mapping["conditions"], required=False)
        _texts(mapping["evidence"])
        key = (mapping["object_key"], mapping["source_version"])
        if key not in by_key:
            raise ValueError("mapping source version missing")
        if mapping["mapping_id"] in ids:
            raise ValueError("duplicate mapping ID")
        ids.add(mapping["mapping_id"])
        target = mapping["target"]
        binding = key + tuple(target[k] for k in (
            "domain", "taxonomy_id", "taxonomy_version", "category_id"))
        if binding in bindings:
            raise ValueError("ambiguous duplicate mapping")
        bindings.add(binding)
        relation = mapping["relation"]
        if relation not in RELATIONS:
            raise ValueError("unsupported relation")
        if relation == "equivalent" and (
            target["definition"] != by_key[key]["meaning"] or mapping["conditions"]
        ):
            raise ValueError("equivalence requires identical meaning and no added conditions")
        if relation == "conditional" and not mapping["conditions"]:
            raise ValueError("conditional relation requires conditions")
    return by_key


def load_catalog(raw: bytes, *, trusted_sha256: str):
    """Verify an out-of-band digest before parsing; not a signature or ACL."""
    if (type(raw) is not bytes or type(trusted_sha256) is not str
            or re.fullmatch(r"[0-9a-f]{64}", trusted_sha256) is None
            or not hmac.compare_digest(hashlib.sha256(raw).hexdigest(), trusted_sha256)):
        raise ValueError("catalog digest mismatch or missing trusted pin")
    catalog = strict_json_loads(raw)
    validate_catalog(catalog)
    return catalog


def discover(raw: bytes, *, trusted_sha256: str, domain: str, purpose: str,
             audience: str, taxonomy_id: str, taxonomy_version: str,
             category_id: str):
    """Return scoped discovery candidates; never resolve actions or permissions.

    Caller identity, permitted audience, and trusted pin are host inputs, not
    self-asserted request fields in any untrusted adapter. Never expose the raw
    private catalog to an unauthorized client. No fuzzy or transitive promotion.
    """
    context = {"domain": domain, "purpose": purpose, "audience": audience}
    _context(context)
    for value in (taxonomy_id, taxonomy_version, category_id):
        _text(value)
    catalog = load_catalog(raw, trusted_sha256=trusted_sha256)
    records = validate_catalog(catalog)
    results = []
    for mapping in catalog["mappings"]:
        target = mapping["target"]
        if (target["domain"], target["taxonomy_id"], target["taxonomy_version"],
                target["category_id"]) != (domain, taxonomy_id, taxonomy_version, category_id):
            continue
        source = records[(mapping["object_key"], mapping["source_version"])]
        if context not in source["restrictions"]["scopes"]:
            continue
        # Return the source snapshot unchanged, not a translated assertion.
        results.append({"source": source, "mapping": mapping,
                        "catalog_sha256": trusted_sha256,
                        "disposition": ("hold" if mapping["relation"] in
                                        {"incompatible", "unresolved"} else "candidate"),
                        "applicability": "requires_review",
                        "authority_effect": "none"})
    return sorted(results, key=lambda result: result["mapping"]["mapping_id"])


def _encode(catalog):
    validate_catalog(catalog)
    return json.dumps(catalog, ensure_ascii=False, allow_nan=False,
                      sort_keys=True, separators=(",", ":")).encode("utf-8")


def extend_catalog(raw, *, trusted_sha256, records=(), mappings=()):
    """Propose an append-only successor, never modify or admit the old catalog."""
    catalog = load_catalog(raw, trusted_sha256=trusted_sha256)
    if type(records) not in (list, tuple) or type(mappings) not in (list, tuple):
        raise ValueError("expected new records and mappings as sequences")
    catalog["records"].extend(records)
    catalog["mappings"].extend(mappings)
    return _encode(catalog)


def export_for_scope(raw, *, trusted_sha256, **query):
    """Return a selective portable bundle and its transfer receipt.

    The trusted host must independently authorize disclosure of the complete
    selected snapshots and receipt. This function does not redact or publish.
    Any exported pin must be distributed through a separate trusted channel.
    """
    hits = discover(raw, trusted_sha256=trusted_sha256, **query)
    records = {}
    mappings = []
    for hit in hits:
        source = hit["source"]
        records[(source["object_key"], source["version"])] = source
        mappings.append(hit["mapping"])
    exported = _encode({"schema_version": "semantic-discovery.v1",
                        "records": list(records.values()), "mappings": mappings})
    return exported, {"source_catalog_sha256": trusted_sha256,
                      "export_sha256": hashlib.sha256(exported).hexdigest(),
                      "scope": dict(query), "mapping_ids": [m["mapping_id"] for m in mappings],
                      "authority_effect": "none"}


def discover_federated(catalogs, **query):
    """Discover across separately pinned catalogs; conflict is a hold/error.

    Check conflicts before filtering by audience: a permissive catalog must
    never mask a contradictory restricted snapshot of the same identity.
    Catalog selection and pin authenticity are the trusted host's job.
    """
    records, mappings = {}, {}
    bindings = {}
    hits = {}
    categories = {}

    def check_category(target):
        key = tuple(target[k] for k in ("domain", "taxonomy_id", "taxonomy_version", "category_id"))
        if key in categories and categories[key] != target["definition"]:
            raise ValueError("federated taxonomy category conflict")
        categories[key] = target["definition"]

    for raw, pin in catalogs:
        catalog = load_catalog(raw, trusted_sha256=pin)
        for source in catalog["records"]:
            check_category(source["origin"])
            key = (source["object_key"], source["version"])
            if key in records and records[key] != source:
                raise ValueError("federated source conflict")
            records[key] = source
        for mapping in catalog["mappings"]:
            key = mapping["mapping_id"]
            target = mapping["target"]
            check_category(target)
            binding = (mapping["object_key"], mapping["source_version"]) + tuple(
                target[k] for k in ("domain", "taxonomy_id", "taxonomy_version", "category_id"))
            if key in mappings and mappings[key] != mapping:
                raise ValueError("federated mapping conflict")
            if binding in bindings and bindings[binding] != key:
                raise ValueError("federated ambiguous binding")
            mappings[key] = mapping
            bindings[binding] = key
        for result in discover(raw, trusted_sha256=pin, **query):
            key = result["mapping"]["mapping_id"]
            if key not in hits:
                hits[key] = {k: v for k, v in result.items() if k != "catalog_sha256"}
                hits[key]["catalog_sha256s"] = []
            if pin not in hits[key]["catalog_sha256s"]:
                hits[key]["catalog_sha256s"].append(pin)
    for hit in hits.values():
        hit["catalog_sha256s"].sort()
    return [hits[key] for key in sorted(hits)]


def composition_candidates(catalogs, **query):
    """Propose pairwise review, not proof of compatibility or executable plans."""
    results = [hit for hit in discover_federated(catalogs, **query)
               if hit["mapping"]["relation"] == "composable"]
    return [{"inputs": [a, b], "disposition": "requires_composition_review",
             "authority_effect": "none"}
            for i, a in enumerate(results) for b in results[i + 1:]
            if a["source"]["object_key"] != b["source"]["object_key"]]


def taxonomy_successor_proposal(raw, *, trusted_sha256, old_mapping_id, new_mapping_id):
    """Compare exact versions without auto-following redirects or admitting them."""
    _text(old_mapping_id)
    _text(new_mapping_id)
    catalog = load_catalog(raw, trusted_sha256=trusted_sha256)
    indexed = {m["mapping_id"]: m for m in catalog["mappings"]}
    if old_mapping_id not in indexed or new_mapping_id not in indexed:
        raise ValueError("unknown mapping version")
    old, new = indexed[old_mapping_id], indexed[new_mapping_id]
    a, b = old["target"], new["target"]
    if (old["object_key"], a["domain"], a["taxonomy_id"]) != (
            new["object_key"], b["domain"], b["taxonomy_id"]):
        raise ValueError("successor crosses identity or taxonomy boundary")
    if a["taxonomy_version"] == b["taxonomy_version"]:
        raise ValueError("successor must name a different explicit taxonomy version")
    sources = validate_catalog(catalog)
    return {"previous": {"mapping": old, "source": sources[(old["object_key"], old["source_version"])]},
            "proposed": {"mapping": new, "source": sources[(new["object_key"], new["source_version"])]},
            "catalog_sha256": trusted_sha256, "disposition": "requires_redirect_review",
            "authority_effect": "none", "automatic_redirect": False}
