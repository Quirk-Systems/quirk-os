"""Paired decision-brief exercise using declared moves as read-only context."""

from __future__ import annotations

import re
from collections import defaultdict
from typing import Any

from sync_control_plane.skill_runtime import manifest_digest

from .common import CANDIDATE_PREFIX, sha256_json


REQUIRED_MOVES = ("normalize_claims", "map_contradictions")


def _object(value: Any, name: str, fields: set[str] | None = None) -> dict:
    if not isinstance(value, dict):
        raise ValueError(f"{name} must be an object")
    if fields is not None and set(value) != fields:
        raise ValueError(f"{name} must have fields {sorted(fields)}")
    return value


def _text(value: Any, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a nonempty string")
    return value


def _items(value: Any, name: str) -> list:
    if not isinstance(value, list) or not value:
        raise ValueError(f"{name} must be a nonempty list")
    return value


def _strings(value: Any, name: str) -> list[str]:
    items = [_text(item, name) for item in _items(value, name)]
    if len(set(items)) != len(items):
        raise ValueError(f"{name} must have distinct entries")
    return items


def _bind_source(source: dict, manifest: dict) -> dict:
    """The caller obtains the source from next_run_context with on-disk verification."""
    _object(source, "source")
    _object(manifest, "manifest")
    candidate_id = _text(source.get("candidate_id"), "source.candidate_id")
    if (
        not candidate_id.startswith(CANDIDATE_PREFIX)
        or source.get("state") != "promoted"
        or source.get("tier") != "reviewed_candidate"
        or source.get("runtime_loadable") is not False
    ):
        raise ValueError("source must be a reviewed candidate context entry with runtime_loadable false")
    if manifest.get("id") != candidate_id or manifest.get("status") != "candidate":
        raise ValueError("candidate identity or status differs from reviewed source")

    method = _object(manifest.get("method"), "manifest.method")
    declared = _strings(method.get("moves"), "manifest.method.moves")
    for move in REQUIRED_MOVES:
        if move not in declared:
            raise ValueError(f"candidate lacks required move {move}")

    integrity = _object(manifest.get("integrity"), "manifest.integrity")
    digest = manifest_digest(manifest)
    if digest != integrity.get("manifest_sha256") or digest != source.get("manifest_sha256"):
        raise ValueError("manifest digest differs from reviewed source")
    blob = _text(source.get("source_blob_sha"), "source.source_blob_sha")
    if not re.fullmatch("[0-9a-f]{40}", blob) or blob != integrity.get("source_blob_sha"):
        raise ValueError("skill blob differs from reviewed source")
    suite_digest = _text(source.get("eval_suite_sha256"), "source.eval_suite_sha256")
    if not re.fullmatch("[0-9a-f]{64}", suite_digest):
        raise ValueError("source.eval_suite_sha256 must be a SHA-256 digest")
    return {
        "candidate_id": candidate_id,
        "manifest_sha256": digest,
        "source_blob_sha": blob,
        "eval_suite_sha256": suite_digest,
        "promotion_receipt_ref": _text(source.get("promotion_receipt_ref"), "source.promotion_receipt_ref"),
        "moves_used": list(REQUIRED_MOVES),
    }


def _brief(claims: list[dict]) -> dict:
    values = sorted({claim["value"] for claim in claims})
    return {
        "state": "agreed" if len(values) == 1 else "conflict",
        "values": values,
        "sources": sorted(claim["id"] for claim in claims),
    }


def _oracle(entry: dict, claims: list[dict], key: str) -> dict:
    _object(entry, f"expected[{key}]", {"state", "values", "sources"})
    sources = _strings(entry["sources"], f"expected[{key}].sources")
    values = _strings(entry["values"], f"expected[{key}].values")
    by_id = {claim["id"]: claim for claim in claims}
    if not set(sources) <= by_id.keys():
        raise ValueError(f"expected[{key}] references an unknown source for this key")
    state = entry["state"]
    if state != ("agreed" if len(values) == 1 else "conflict"):
        raise ValueError(f"expected[{key}] state disagrees with its values")
    if set(values) != {by_id[source]["value"] for source in sources}:
        raise ValueError(f"expected[{key}] state or values disagree with its cited sources")
    return {"state": state, "values": sorted(values), "sources": sorted(sources)}


def _compare_case(case: dict) -> dict:
    _object(case, "case", {"id", "domain", "claims", "expected"})
    case_id = _text(case["id"], "case.id")
    domain = _text(case["domain"], "case.domain")
    by_key = defaultdict(list)
    claim_ids = set()
    for claim in _items(case["claims"], "case.claims"):
        _object(claim, "claim", {"id", "key", "value"})
        claim_id = _text(claim["id"], "claim.id")
        key = _text(claim["key"], "claim.key")
        _text(claim["value"], "claim.value")
        if claim_id in claim_ids:
            raise ValueError(f"duplicate claim id {claim_id} in {case_id}")
        claim_ids.add(claim_id)
        by_key[key].append(claim)

    oracle = _object(case["expected"], "case.expected")
    if oracle.keys() != by_key.keys():
        raise ValueError(f"expected keys must exactly match claim keys in {case_id}")
    baseline, candidate, correctness = {}, {}, {}
    for key, claims in sorted(by_key.items()):
        baseline[key] = _brief(claims[:1])
        candidate[key] = _brief(claims)
        expected = _oracle(oracle[key], claims, key)
        correctness[key] = {"baseline": baseline[key] == expected, "candidate": candidate[key] == expected}
    return {
        "id": case_id,
        "domain": domain,
        # The baseline depends on ordering, but reordering a sample does not supply fresh evidence.
        "sample_id": sha256_json(sorted((claim["key"], claim["value"]) for claim in case["claims"])),
        "input_sha256": sha256_json({"domain": domain, "claims": case["claims"]}),
        "oracle_sha256": sha256_json(oracle),
        "baseline": baseline,
        "candidate": candidate,
        "correctness": correctness,
    }


def compare_transfer(*, source: dict, manifest: dict, trial: dict) -> dict:
    """Score two fixed procedures on identical inputs; reject malformed packets with ValueError.

    This local interpretation of two declared moves does not run a candidate's text.
    The first-claim baseline uses the input order. Both arms are blind to the oracle.
    """
    bound_source = _bind_source(source, manifest)
    _object(trial, "trial", {"revision", "cases"})
    revision = _text(trial["revision"], "trial.revision")
    cases = [_compare_case(case) for case in _items(trial["cases"], "trial.cases")]
    if len({case["id"] for case in cases}) != len(cases):
        raise ValueError("duplicate case id in trial")
    if len({case["sample_id"] for case in cases}) != len(cases):
        raise ValueError("repeated sample in trial")
    checks = [check for case in cases for check in case["correctness"].values()]
    candidate_passes = sum(check["candidate"] for check in checks)
    gains = sum(check["candidate"] and not check["baseline"] for check in checks)
    regressions = sum(check["baseline"] and not check["candidate"] for check in checks)
    source_refs = {
        arm: sum(len(brief["sources"]) for case in cases for brief in case[arm].values())
        for arm in ("baseline", "candidate")
    }
    recommendation = "no_gain"
    if candidate_passes != len(checks):
        recommendation = "revise"
    elif gains:
        recommendation = "repeat_on_new_source"
    receipt = {
        "api_version": "quirk.dev/distill-transfer-comparison/v1alpha1",
        "kind": "DistillTransferComparison",
        "scope": "synthetic_decision_brief_fixture",
        "authority_effect": "none",
        "runtime_loadable": False,
        "source": bound_source,
        "revision": revision,
        "trial_sha256": sha256_json(trial),
        "cases": cases,
        "metrics": {
            "keys": len(checks),
            "baseline_passes": sum(check["baseline"] for check in checks),
            "candidate_passes": candidate_passes,
            "gains": gains,
            "regressions": regressions,
            "baseline_source_refs": source_refs["baseline"],
            "candidate_source_refs": source_refs["candidate"],
            "extra_source_refs": source_refs["candidate"] - source_refs["baseline"],
            "human_effort_minutes": None,
        },
        "recommendation": recommendation,
    }
    receipt["receipt_sha256"] = sha256_json(receipt)
    return receipt
