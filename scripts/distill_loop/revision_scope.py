"""Prepare a decision-brief comparison for an explicitly named Git revision."""

from __future__ import annotations

import re
from collections import defaultdict
from copy import deepcopy
from pathlib import PureWindowsPath
from urllib.parse import quote

from .common import sha256_json
from .transfer import _items, _object, _oracle, _text


def _repository(value: str) -> str:
    value = _text(value, "repository")
    parts = value.split("/")
    if len(parts) != 2:
        raise ValueError("repository must be an owner/repository name")
    owner, repo = parts
    if (
        not re.fullmatch(r"[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*", owner)
        or not re.fullmatch(r"[A-Za-z0-9_.-]+", repo)
        or repo in {".", ".."}
    ):
        raise ValueError("repository must be an owner/repository name")
    return value


def _commit(value: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"[a-f0-9]{40}", value):
        raise ValueError("revision must be a full 40-character lowercase Git commit SHA")
    return value


def _source_url(repository: str, revision: str, claim: dict) -> str:
    path = _text(claim["path"], "claim.path")
    if (
        not path.isprintable()
        or any(char in path for char in ("\\", "?", "#", "%"))
        or any(part in {"", ".", ".."} for part in path.split("/"))
        or PureWindowsPath(path).drive
    ):
        raise ValueError("claim.path must be a safe repository-relative file path")
    line = claim["line"]
    if type(line) is not int or line < 1:
        raise ValueError("claim.line must be a positive integer")
    return f"https://github.com/{repository}/blob/{revision}/{quote(path)}#L{line}"


def _prepare_case(case: dict, repository: str, scoped: bool) -> tuple[dict, dict]:
    _object(case, "case", {"id", "domain", "question", "target_revision", "claims", "expected"})
    case_id = _text(case["id"], "case.id")
    domain = _text(case["domain"], "case.domain")
    question = _text(case["question"], "case.question")
    target = _commit(case["target_revision"])
    included, excluded, selected = [], [], []
    all_keys, seen_ids = set(), set()
    selected_by_key = defaultdict(list)
    for claim in _items(case["claims"], "case.claims"):
        _object(claim, "claim", {"id", "key", "value", "revision", "path", "line"})
        claim_id = _text(claim["id"], "claim.id")
        if claim_id in seen_ids:
            raise ValueError(f"duplicate claim id {claim_id} in {case_id}")
        seen_ids.add(claim_id)
        key = _text(claim["key"], "claim.key")
        value = _text(claim["value"], "claim.value")
        revision = _commit(claim["revision"])
        ref = {"id": claim_id, "url": _source_url(repository, revision, claim)}
        all_keys.add(key)
        if scoped and revision != target:
            excluded.append(ref)
            continue
        included.append(ref)
        item = {"id": claim_id, "key": key, "value": value}
        selected.append(item)
        selected_by_key[key].append(item)

    # The selector has finished before the answer key is examined.
    if all_keys != selected_by_key.keys():
        raise ValueError(f"evaluated key lacks evidence at target revision in {case_id}")
    expected = _object(case["expected"], "case.expected")
    if all_keys != expected.keys():
        raise ValueError(f"expected keys must exactly match claim keys in {case_id}")
    for key, claims in selected_by_key.items():
        _oracle(expected[key], claims, key)
    trial_case = {"id": case_id, "domain": domain, "claims": selected, "expected": deepcopy(expected)}
    evidence = {
        "id": case_id,
        "question": question,
        "target_revision": target,
        "included_sources": included,
        "excluded_sources": excluded,
    }
    return trial_case, evidence


def prepare_revision_trial(packet: dict, *, scoped: bool) -> tuple[dict, dict]:
    """Return trial inputs and pinned source locators. This does not fetch or authenticate source lines."""
    if type(scoped) is not bool:
        raise ValueError("scoped must be a boolean")
    _object(packet, "packet", {"revision", "repository", "cases"})
    revision = _text(packet["revision"], "packet.revision")
    repository = _repository(packet["repository"])
    cases, evidence = [], []
    seen = set()
    for case in _items(packet["cases"], "packet.cases"):
        prepared, refs = _prepare_case(case, repository, scoped)
        if prepared["id"] in seen:
            raise ValueError(f"duplicate case id {prepared['id']}")
        seen.add(prepared["id"])
        cases.append(prepared)
        evidence.append(refs)
    return {"revision": revision, "cases": cases}, {
        "procedure": "match_target_revision" if scoped else "all_revisions",
        "repository": repository,
        "packet_sha256": sha256_json(packet),
        "cases": evidence,
    }
