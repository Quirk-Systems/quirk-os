"""Offline observation adapter: a Git lock is evidence, never permission."""
from __future__ import annotations

import hashlib
import re
import subprocess
from pathlib import Path

from .content import strict_json_loads
from .semantic_discovery import _encode

FIELDS = {"domain", "repository", "commit", "path", "blob_sha",
          "pointer", "expected", "limitation"}
SHA = re.compile(r"[0-9a-f]{40}")
DOMAINS = {"application", "agent", "skill", "plugin", "service",
           "framework", "resource", "experience", "core"}


def _resolve_pointer(data, pointer):
    if not pointer.startswith("/"):
        raise ValueError("invalid JSON pointer")
    for token in pointer[1:].split("/"):
        if re.search(r"~(?![01])", token):
            raise ValueError("invalid JSON pointer escape")
        key = token.replace("~1", "/").replace("~0", "~")
        if type(data) is list:
            if re.fullmatch(r"0|[1-9][0-9]*", key) is None:
                raise ValueError("invalid list index")
            data = data[int(key)]
        elif type(data) is dict:
            data = data[key]
        else:
            raise ValueError("pointer leaves container")
    return data


def validate_lock(lock):
    if type(lock) is not dict or set(lock) != FIELDS:
        raise ValueError("invalid observation lock shape")
    for field in FIELDS - {"pointer"}:
        value = lock[field]
        if type(value) is not str or not value.strip() or value != value.strip():
            raise ValueError("invalid observation field")
    if lock["domain"] not in DOMAINS:
        raise ValueError("unknown observation domain")
    if not re.fullmatch(r"Quirk-Systems/[A-Za-z0-9_.-]+", lock["repository"]):
        raise ValueError("unexpected repository")
    if not SHA.fullmatch(lock["commit"]) or not SHA.fullmatch(lock["blob_sha"]):
        raise ValueError("unpinned source")
    parts = lock["path"].split("/")
    if any(part in ("", ".", "..") for part in parts) or "\\" in lock["path"]:
        raise ValueError("unsafe source path")
    if lock["pointer"] is not None and type(lock["pointer"]) is not str:
        raise ValueError("invalid observation pointer")


def verify_observation(lock, raw):
    validate_lock(lock)
    if type(raw) is not bytes:
        raise ValueError("raw source bytes required")
    git_blob = hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()
    if git_blob != lock["blob_sha"]:
        raise ValueError("source blob mismatch")
    if lock["pointer"] is None:
        observed = lock["expected"] in raw.decode("utf-8")
    else:
        try:
            observed = _resolve_pointer(strict_json_loads(raw), lock["pointer"]) == lock["expected"]
        except (KeyError, IndexError, TypeError, ValueError):
            observed = False
    if not observed:
        raise ValueError("source observation mismatch")
    return {**lock, "source_sha256": hashlib.sha256(raw).hexdigest(),
            "disposition": "observed_not_admitted", "authority_effect": "none"}


def read_from_checkouts(checkouts):
    """Caller supplies trusted repository-to-local-directory bindings.

    Git resolves commit:path, not a filesystem path. No clone, pull, writes,
    network, or shell interpolation. Repository identity is host-managed.
    """
    def read(repository, commit, path):
        if repository not in checkouts:
            raise ValueError("checkout not supplied")
        root = Path(checkouts[repository]).resolve()
        return subprocess.check_output(["git", "show", commit + ":" + path],
                                       cwd=root, stderr=subprocess.DEVNULL, timeout=15)
    return read


def inspect_sources(locks, read_source):
    """Return evidence or an explicit hold; never infer absence from failure."""
    seen = set()
    results = []
    for lock in locks:
        validate_lock(lock)
        key = (lock["domain"], lock["repository"], lock["commit"], lock["path"])
        if key in seen:
            raise ValueError("duplicate observation")
        seen.add(key)
        try:
            evidence = verify_observation(lock, read_source(lock["repository"],
                                                           lock["commit"], lock["path"]))
        except Exception:
            evidence = {"domain": lock["domain"], "repository": lock["repository"],
                        "commit": lock["commit"], "path": lock["path"],
                        "disposition": "hold_source_unverified", "authority_effect": "none"}
        results.append(evidence)
    return results


def _ref(observation):
    return ("https://github.com/" + observation["repository"] + "/blob/" +
            observation["commit"] + "/" + observation["path"])


def build_authority_trial(locks, read_source):
    """Build one actual-source cross-domain candidate, without admitting it.

    Verify inputs afresh. No result from a missing or stale source, no fabricated
    taxonomy. Local categories are descriptive projections of observed fields.
    """
    required = {"core": "capability_never_implies_authority",
                "agent": "candidate",
                "skill": "quirk-semantic-label-foundry",
                "application": "A handle is display text, not a verified\nidentity."}
    matches = {}
    for item in inspect_sources(locks, read_source):
        domain = item["domain"]
        if (item["disposition"] == "observed_not_admitted"
                and domain in required and item["expected"] == required[domain]):
            if domain in matches:
                raise ValueError("ambiguous trial source")
            matches[domain] = item
    if set(matches) != set(required):
        raise ValueError("authority trial requires all four pinned sources")
    core = matches["core"]
    source = {"object_key": "core.invariant.capability_never_implies_authority",
              "version": "0.2.0",
              "origin": {"domain": "framework", "taxonomy_id": "quirk-core.contract-tranche",
                         "taxonomy_version": "0.2.0", "category_id": core["expected"],
                         "definition": core["expected"]},
              "meaning": core["expected"], "provenance": [_ref(core)],
              "restrictions": {"scopes": [{"domain": d, "purpose": "semantic-review",
                                           "audience": "internal-reviewer"}
                                          for d in ("application", "agent", "skill")],
                               "obligations": ["No execution, admission or disclosure authority follows from this record."]},
              "ownership": {"status": "unverified", "refs": []},
              "uncertainty": "Frozen source invariant; target interpretation is an unreviewed candidate.",
              "evidence": ["sha256:" + core["source_sha256"]],
              "applicability": ["Descriptive review only; authority requires independent resolution."]}
    targets = {"application": ("feed.identity-description", "display-handle",
                               "Display labels do not authenticate identity."),
               "agent": ("quirk-os.agent-registry", "candidate",
                         "A candidate agent registry entry is not an execution grant."),
               "skill": ("quirk-os.skill-registry", "quirk-semantic-label-foundry",
                         "A listed skill does not become an admitted runtime capability.")}
    mappings = []
    for domain, (taxonomy, category, definition) in targets.items():
        obs = matches[domain]
        mappings.append({"mapping_id": "mapping.authority-trial." + domain,
                         "object_key": source["object_key"], "source_version": source["version"],
                         "target": {"domain": domain, "taxonomy_id": taxonomy,
                                    "taxonomy_version": obs["commit"], "category_id": category,
                                    "definition": definition},
                         "relation": "analogous",
                         "rationale": "Observed source supports a descriptive candidate for independent review.",
                         "uncertainty": "Candidate mapping; destination policy and usefulness not verified.",
                         "conditions": ["No execution or admission from discovery."],
                         "evidence": [_ref(obs), "sha256:" + obs["source_sha256"]]})
    return _encode({"schema_version": "semantic-discovery.v1",
                    "records": [source], "mappings": mappings})
