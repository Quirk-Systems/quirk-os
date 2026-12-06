"""Run a read-only comparison against a verified local Distill Loop export."""

from __future__ import annotations

import json
from contextlib import contextmanager
from pathlib import Path

from .common import DISTILLED_EVAL_DIR, LEDGER_PATH, SCHEMA_FILES, schema_errors, sha256_json_without_keys
from .context import next_run_context, on_disk_source_problems
from .revision_scope import prepare_revision_trial
from .transfer import compare_transfer


def _unique_fields(pairs: list) -> dict:
    item = {}
    for key, value in pairs:
        if key in item:
            raise ValueError(f"duplicate JSON field: {key}")
        item[key] = value
    return item


def _read(path: Path):
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique_fields)


def _reviewed_source(root: Path, ledger: dict, candidate_id: str) -> tuple[dict, dict]:
    schema_path = Path(__file__).resolve().parents[2] / SCHEMA_FILES["distill_ledger"]
    problems = schema_errors(_read(schema_path), ledger)
    if problems:
        raise ValueError("invalid distill ledger: " + "; ".join(problems))
    context = next_run_context(ledger)
    if context["ledger_errors"]:
        raise ValueError("invalid distill ledger: " + "; ".join(context["ledger_errors"]))
    source = next((entry for entry in context["context_sources"] if entry["candidate_id"] == candidate_id), None)
    if source is None:
        raise ValueError(f"{candidate_id} is absent from reviewed candidate context")
    if source["eval_suite_ref"] != f"{DISTILLED_EVAL_DIR}/{candidate_id}.json":
        raise ValueError("reviewed eval suite is outside its candidate package layout")
    root = root.resolve()
    for field in ("manifest_path", "source_path", "eval_suite_ref"):
        if not (root / source[field]).resolve().is_relative_to(root):
            raise ValueError(f"{field} resolves outside the reviewed root")
    problems = on_disk_source_problems(root, source)
    if problems:
        raise ValueError("; ".join(problems))
    return source, _read(root / source["manifest_path"])


def _claim_pairs(receipt: dict) -> set[tuple[str, str]]:
    return {
        (key, value)
        for case in receipt["cases"]
        for key, brief in case["candidate"].items()
        for value in brief["values"]
    }


def _link_followup(prior: dict, current: dict) -> None:
    """Bind a successful first comparison to fresh domain, case and sample inputs."""
    if prior["revision"] == current["revision"]:
        raise ValueError("the follow-up requires a distinct trial revision")
    for field in ("domain", "id", "sample_id"):
        prior_values = {case[field] for case in prior["cases"]}
        if any(case[field] in prior_values for case in current["cases"]):
            raise ValueError(f"follow-up repeats a prior {field}")
    prior_claims = _claim_pairs(prior)
    if prior_claims.intersection(_claim_pairs(current)):
        raise ValueError("follow-up reuses a prior claim's key and value")
    current["previous_trial"] = {key: prior[key] for key in (
        "receipt_sha256", "revision", "trial_sha256", "metrics", "recommendation"
    )}
    if current["recommendation"] == "repeat_on_new_source":
        current["recommendation"] = "seek_independent_trial"


@contextmanager
def _reviewed_export(root: Path, candidate_id: str):
    ledger_path = root / LEDGER_PATH
    if not ledger_path.resolve().is_relative_to(root.resolve()):
        raise ValueError("ledger resolves outside the reviewed root")
    ledger = _read(ledger_path)
    source, manifest = _reviewed_source(root, ledger, candidate_id)

    yield source, manifest, ledger["ledger_sha256"]
    if _read(ledger_path) != ledger:
        raise ValueError("the reviewed ledger changed during comparison; retry against a stable export")


def _score(export: tuple, trial: dict, *, scope: str | None = None) -> dict:
    source, manifest, ledger_sha = export
    receipt = compare_transfer(source=source, manifest=manifest, trial=trial)
    receipt["ledger_sha256"] = ledger_sha
    if scope:
        receipt["scope"] = scope
    receipt["receipt_sha256"] = sha256_json_without_keys(receipt, {"receipt_sha256"})
    return receipt


def run_transfer_trial(root: Path, candidate_id: str, trial: Path, *, after: Path | None = None) -> dict:
    with _reviewed_export(root, candidate_id) as export:
        prior = _score(export, _read(after)) if after is not None else None
        if prior is not None and prior["recommendation"] != "repeat_on_new_source":
            raise ValueError("prior trial did not earn a follow-up on a new source")
        result = _score(export, _read(trial))
        if prior is not None:
            _link_followup(prior, result)
            result["receipt_sha256"] = sha256_json_without_keys(result, {"receipt_sha256"})
    return result


def run_revision_trial(root: Path, candidate_id: str, trial: Path) -> dict:
    packet = _read(trial)
    before_input, before_sources = prepare_revision_trial(packet, scoped=False)
    after_input, after_sources = prepare_revision_trial(packet, scoped=True)
    with _reviewed_export(root, candidate_id) as export:
        before = _score(export, before_input, scope="pinned_repository_decision_brief_fixture")
        after = _score(export, after_input, scope="pinned_repository_decision_brief_fixture")
    total = before["metrics"]["keys"]
    reproduced = before["metrics"]["candidate_passes"] < total
    fixed = after["metrics"]["candidate_passes"] == total and after["metrics"]["keys"] == total
    report = {
        "api_version": "quirk.dev/distill-revision-trial/v1alpha1",
        "kind": "DistillRevisionTrial",
        "authority_effect": "none",
        "before": before,
        "after": after,
        "provenance": {"before": before_sources, "after": after_sources},
        "repair_decision": "fixed_on_this_probe" if reproduced and fixed else "no_reproduced_repair",
    }
    report["receipt_sha256"] = sha256_json_without_keys(report, {"receipt_sha256"})
    return report
