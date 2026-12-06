"""Candidate trusted-host port; no identity provider or live grant registry."""
from __future__ import annotations

import hashlib
import json
from copy import deepcopy
from .semantic_discovery import discover_federated, load_catalog, _encode

QUERY_FIELDS = {"domain", "purpose", "audience", "taxonomy_id",
                "taxonomy_version", "category_id"}


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"),
                                     ensure_ascii=False, allow_nan=False).encode()).hexdigest()


class DiscoveryDenied(PermissionError):
    pass


class SemanticHost:
    """Trusted process wiring supplies all callbacks; requests supply none.

    An authorization decision must independently resolve exact scope and live
    revocation. No positive decision is cached. The host must never expose the
    low-level catalog functions as untrusted endpoints.
    """
    def __init__(self, *, catalogs, authenticate=None, authorize=None,
                 review_resolver=None, external_disclosure=None):
        self._catalogs = tuple(catalogs)
        if not self._catalogs:
            raise ValueError("trusted catalog inventory required")
        for raw, pin in self._catalogs:
            load_catalog(raw, trusted_sha256=pin)
        self._authenticate = authenticate
        self._authorize = authorize
        self._review = review_resolver
        self._external = external_disclosure

    @staticmethod
    def _allowed(callback, binding):
        try:
            return callback is not None and callback(deepcopy(binding)) is True
        except Exception:
            return False

    def _binding(self, credential, query, action):
        if type(query) is not dict or set(query) != QUERY_FIELDS or any(
            type(v) is not str or not v.strip() or v != v.strip() for v in query.values()
        ):
            raise DiscoveryDenied("invalid request")
        try:
            actor = self._authenticate(credential) if self._authenticate else None
        except Exception:
            actor = None
        if type(actor) is not str or not actor.strip() or actor != actor.strip():
            raise DiscoveryDenied("authentication required")
        binding = {"principal": actor, "action": action, "query": deepcopy(query),
                   "catalog_sha256s": sorted({pin for _, pin in self._catalogs})}
        if not self._allowed(self._authorize, binding):
            raise DiscoveryDenied("authorization required")
        return binding

    def _hits(self, binding):
        try:
            hits = discover_federated(self._catalogs, **binding["query"])
        except (ValueError, TypeError, KeyError):
            raise DiscoveryDenied("discovery unavailable") from None
        for hit in hits:
            review_binding = {"source_digest": digest(hit["source"]),
                              "mapping_digest": digest(hit["mapping"]),
                              "catalog_sha256s": hit["catalog_sha256s"]}
            hit["mapping_review"] = ("independently_verified"
                                     if self._allowed(self._review, review_binding)
                                     else "unreviewed")
        if not self._allowed(self._authorize, dict(binding, result_digest=digest(hits))):
            raise DiscoveryDenied("result disclosure not authorized")
        return hits

    def discover(self, credential, query):
        return self._hits(self._binding(credential, query, "discover"))

    def export(self, credential, query, *, external=False, destination=None):
        if type(external) is not bool or (external and (
            type(destination) is not str or not destination.strip() or destination != destination.strip()
        )) or (not external and destination is not None):
            raise DiscoveryDenied("invalid export request or missing destination")
        binding = self._binding(credential, query,
                                "export_external" if external else "export_internal")
        if external:
            binding["destination"] = destination
            if not self._allowed(self._authorize, binding):
                raise DiscoveryDenied("destination not authorized")
        hits = self._hits(binding)
        if any(hit["mapping_review"] != "independently_verified"
               or hit["disposition"] != "candidate" for hit in hits):
            raise DiscoveryDenied("mapping review or applicability hold")
        records = {}
        mappings = []
        for hit in hits:
            source = hit["source"]
            if external and source["ownership"]["status"] != "verified":
                raise DiscoveryDenied("external disclosure requires verified rights")
            records[(source["object_key"], source["version"])] = source
            mappings.append(hit["mapping"])
        raw = _encode({"schema_version": "semantic-discovery.v1",
                       "records": list(records.values()), "mappings": mappings})
        receipt = {"schema_version": "semantic-transfer-receipt.v1",
                   "source_catalog_sha256s": binding["catalog_sha256s"],
                   "export_sha256": hashlib.sha256(raw).hexdigest(),
                   "principal": binding["principal"], "query": deepcopy(binding["query"]),
                   "destination": destination,
                   "mapping_ids": [m["mapping_id"] for m in mappings],
                   "authority_effect": "none"}
        final = dict(binding, export_sha256=receipt["export_sha256"],
                     receipt_sha256=digest(receipt))
        # The separate trusted reviewer must resolve actual rights, destination
        # permission and redaction for exact bytes AND receipt. Do not silently
        # alter the original snapshot or claim a redaction succeeded.
        if external and not self._allowed(self._external,
                                          dict(final, export_bytes=raw, receipt=receipt)):
            raise DiscoveryDenied("external disclosure not independently verified")
        if not self._allowed(self._authorize, final):
            raise DiscoveryDenied("export disclosure not authorized")
        return raw, receipt
