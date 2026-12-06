"""Candidate semantic discovery; labels describe, policies decide.

Only an authorized host may load a private catalog and supply its independently
pinned digest and caller context. This module authenticates neither callers nor
source assertions, grants no authority, and performs no external writes.
"""
from __future__ import annotations

import hashlib
import hmac
import re

from .content import strict_json_loads

DOMAINS = frozenset(("application", "agent", "skill", "plugin", "service",
                     "framework", "resource", "experience"))
RELATIONS = frozenset(("equivalent", "broader", "narrower", "analogous",
                       "composable", "conditional", "incompatible", "unresolved"))
SOURCE_FIELDS = {"object_key", "version", "origin", "meaning", "provenance",
                 "restrictions", "uncertainty", "evidence", "applicability"}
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
    for record in records:
        _shape(record, SOURCE_FIELDS)
        for field in ("object_key", "version", "meaning", "uncertainty"):
            _text(record[field])
        _target(record["origin"])
        for field in ("provenance", "evidence", "applicability"):
            _texts(record[field])
        scopes = record["restrictions"]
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
        if context not in source["restrictions"]:
            continue
        # Return the source snapshot unchanged, not a translated assertion.
        results.append({"source": source, "mapping": mapping,
                        "catalog_sha256": trusted_sha256,
                        "disposition": ("hold" if mapping["relation"] in
                                        {"incompatible", "unresolved"} else "candidate"),
                        "applicability": "requires_review",
                        "authority_effect": "none"})
    return sorted(results, key=lambda result: result["mapping"]["mapping_id"])
