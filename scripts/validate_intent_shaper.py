#!/usr/bin/env python3
"""Validate the Quirk Intent Shaper candidate contracts and fixtures."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from importlib.metadata import version as package_version
import platform
from pathlib import Path
import subprocess
import sys

from jsonschema import Draft202012Validator, FormatChecker
import yaml

from intent_shaper.policy import SOURCE_RANK, evaluate_cases, validate_plan_policy
from intent_shaper.runtime_scope import (
    GRANT_PATH,
    ISSUE_REF,
    REASON_CODES,
    build_decision_request,
    decision_request_schema_errors,
    evaluate_grant,
    grant_schema_errors,
    materialize_cases,
    observe_repository_prerequisites,
    runtime_manifest_present,
)
from sync_control_plane.content import strict_json_loads


EVALUATED_CANDIDATE_SHA = "f5effa3d6da3e5879e10007492aeff39a1c643be"
RUNTIME_SCOPE_OUTPUT = "evals/intent-shaper/conformance-results/qis-018.runtime-scope.json"


def git_output(repo: Path, *args: str) -> str:
    return subprocess.check_output(["git", "-C", str(repo), *args], text=True).strip()


REQUIRED_INVARIANTS = {
    "current_explicit_instruction_outranks_memory",
    "purpose_partition_prevents_preference_leakage",
    "persona_is_lens_not_identity_or_authority",
    "platform_affect_changes_form_not_semantic_decision",
    "negative_constraints_apply_before_style_optimization",
    "personalization_off_disables_saved_retrieval",
    "inference_never_self_promotes",
    "feedback_requires_immutable_receipt",
}
REQUIRED_PROHIBITIONS = {
    "sensitive_inference_without_consent",
    "permanent_persona_assignment",
    "impersonate_user",
    "cross_purpose_preference_leakage",
    "model_confidence_as_authority",
    "protected_action_from_preference",
}


def canonical_hash(value: object) -> str:
    payload = json.dumps(value, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def validate_plan(plan: object, schema: dict) -> list[str]:
    """Validate timestamp formats and plan-level policy through one boundary."""

    schema_errors = sorted(
        Draft202012Validator(schema, format_checker=FormatChecker()).iter_errors(plan),
        key=lambda error: tuple(map(str, error.absolute_path)),
    )
    if schema_errors:
        return [f"{'/'.join(map(str, error.absolute_path))}:{error.message}" for error in schema_errors]
    return validate_plan_policy(plan)


def validate_policy(policy: object) -> list[str]:
    """Validate executable policy shape and detect drift from the evaluator."""

    if not isinstance(policy, dict):
        return ["policy:root:not_an_object"]
    errors: list[str] = []
    expected_keys = {
        "api_version",
        "kind",
        "metadata",
        "invariants",
        "precedence",
        "adaptation",
        "prohibited",
    }
    if set(policy) != expected_keys:
        errors.append("policy:root:unexpected_or_missing_fields")
    if policy.get("api_version") != "quirk.dev/policy/v1alpha1" or policy.get("kind") != "Policy":
        errors.append("policy:identity:invalid")

    metadata = policy.get("metadata")
    if not isinstance(metadata, dict):
        errors.append("policy:metadata:invalid")
    else:
        if metadata.get("id") != "policy.personalization-adaptation":
            errors.append("policy:metadata:id_mismatch")
        if metadata.get("version") != "0.2.0":
            errors.append("policy:metadata:version_mismatch")
        if metadata.get("status") != "candidate":
            errors.append("policy:metadata:status_must_be_candidate")

    precedence = policy.get("precedence")
    executable_precedence = [name for name, _ in sorted(SOURCE_RANK.items(), key=lambda item: item[1], reverse=True)]
    if precedence != executable_precedence:
        errors.append("policy:precedence:evaluator_drift")

    invariants = policy.get("invariants")
    if not isinstance(invariants, list) or set(invariants) != REQUIRED_INVARIANTS:
        errors.append("policy:invariants:invalid")

    adaptation = policy.get("adaptation")
    if not isinstance(adaptation, dict):
        errors.append("policy:adaptation:invalid")
    else:
        if adaptation.get("default_mode") != "propose_only" or adaptation.get("auto_apply") is not False:
            errors.append("policy:adaptation:authority_expansion")
        required_human = {"update_memory", "change_settings", "confirm_persona", "activate_skill", "deploy_generated_ui"}
        if set(adaptation.get("human_required", [])) != required_human:
            errors.append("policy:adaptation:human_gate_drift")

    prohibited = policy.get("prohibited")
    if not isinstance(prohibited, list) or set(prohibited) != REQUIRED_PROHIBITIONS:
        errors.append("policy:prohibited:invalid")
    return errors


def evaluate_runtime_scope_suite(suite: dict, schema: dict) -> tuple[list[dict], list[str]]:
    """Run QIS-018 fixtures and require every reason code to be exercised."""

    Draft202012Validator.check_schema(schema)
    results = evaluate_cases(materialize_cases(suite))
    errors = [f"fixture:{result['id']}" for result in results if not result["passed"]]
    expected_codes = {code for case in suite["cases"] for code in case["expected"].get("reason_codes", [])}
    errors.extend(f"runtime_scope:uncovered_reason_code:{code}" for code in REASON_CODES if code not in expected_codes)
    errors.extend(f"runtime_scope:unknown_reason_code:{code}" for code in sorted(expected_codes - set(REASON_CODES)))
    if not any(result["actual"].get("status") == "authorized" for result in results):
        errors.append("runtime_scope:positive_fixture_missing")
    return results, errors


def evaluate_repository_grant(repo: Path, schema: dict, as_of: datetime) -> tuple[dict, dict | None, list[str]]:
    """Evaluate the repository's actual grant, or emit Bryan's typed decision request."""

    grant_file = repo / GRANT_PATH
    grant = strict_json_loads(grant_file.read_bytes()) if grant_file.is_file() else None
    observed = (
        observe_repository_prerequisites(grant, repo)
        if isinstance(grant, dict) and not grant_schema_errors(grant, schema)
        else {}
    )
    result = evaluate_grant(grant, as_of=as_of, observed_prerequisites=observed, schema=schema, repo_root=repo)
    repository_grant = {
        "path": GRANT_PATH,
        "present": grant is not None,
        "reason_codes": sorted(result["codes"]),
        "grant_hash": result["grant_hash"],
        "prerequisites": result["prerequisites"],
        "schema_errors": result["schema_errors"],
    }
    if not result["codes"]:
        return repository_grant, None, []
    request = build_decision_request(
        repository_grant["reason_codes"],
        result["prerequisites"],
        manifest_present=runtime_manifest_present(repo),
    )
    errors = [f"decision_request:{error}" for error in decision_request_schema_errors(request, schema)]
    return repository_grant, request, errors


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    parser.add_argument("--output", type=Path)
    parser.add_argument("--candidate-sha", default=EVALUATED_CANDIDATE_SHA)
    parser.add_argument("--runtime-scope-output", type=Path)
    args = parser.parse_args()

    repo = args.repo.resolve()
    schema_path = repo / "schemas/personalization-plan.schema.json"
    receipt_schema_path = repo / "schemas/generated-ui-gate-receipt.schema.json"
    sample_path = repo / "examples/personalization-plan.valid.json"
    cases_path = repo / "evals/intent-shaper/cases.json"
    policy_path = repo / "policies/personalization-adaptation-policy.yaml"
    runtime_scope_schema_path = repo / "schemas/runtime-scope-grant.schema.json"
    runtime_scope_cases_path = repo / "evals/intent-shaper/runtime-scope-cases.json"

    schema = json.loads(schema_path.read_text())
    receipt_schema = json.loads(receipt_schema_path.read_text())
    sample = json.loads(sample_path.read_text())
    suite = json.loads(cases_path.read_text())
    policy = yaml.safe_load(policy_path.read_text())
    runtime_scope_schema = json.loads(runtime_scope_schema_path.read_text())
    runtime_scope_suite = json.loads(runtime_scope_cases_path.read_text())

    Draft202012Validator.check_schema(schema)
    Draft202012Validator.check_schema(receipt_schema)
    receipt_validator = Draft202012Validator(receipt_schema, format_checker=FormatChecker())
    sample_errors = validate_plan(sample, schema)
    policy_errors = validate_policy(policy)
    results = evaluate_cases(suite["cases"])
    receipt_errors: list[str] = []
    for result in results:
        if result["operation"] == "generated_ui_gate":
            receipt_errors.extend(
                f"receipt:{result['id']}:{'/'.join(map(str, error.path))}:{error.message}"
                for error in receipt_validator.iter_errors(result["actual"])
            )
    runtime_scope_results, runtime_scope_errors = evaluate_runtime_scope_suite(runtime_scope_suite, runtime_scope_schema)
    repository_grant, decision_request, decision_request_errors = evaluate_repository_grant(
        repo, runtime_scope_schema, datetime.now(timezone.utc)
    )
    runtime_scope_errors.extend(decision_request_errors)

    errors: list[str] = []
    errors.extend(f"sample:{error}" for error in sample_errors)
    errors.extend(policy_errors)
    errors.extend(receipt_errors)
    errors.extend(f"fixture:{result['id']}" for result in results if not result["passed"])
    errors.extend(runtime_scope_errors)

    all_results = results + runtime_scope_results
    report = {
        "suite_id": suite["suite_id"],
        "status": "passed" if not errors else "failed",
        "schema_valid": True,
        "sample_valid": not sample_errors,
        "policy_valid": not policy_errors,
        "generated_ui_receipt_schema_valid": not receipt_errors,
        "runtime_scope_valid": not runtime_scope_errors,
        "fixtures_passed": sum(1 for result in all_results if result["passed"]),
        "fixtures_total": len(all_results),
        "results": all_results,
        "errors": errors,
    }
    head_sha = git_output(repo, "rev-parse", "HEAD")
    base_sha = git_output(repo, "rev-parse", "HEAD^1") if git_output(repo, "rev-list", "--count", "HEAD") != "1" else head_sha
    merge_base_sha = git_output(repo, "merge-base", args.candidate_sha, head_sha)
    ancestry_exit = subprocess.run(
        ["git", "-C", str(repo), "merge-base", "--is-ancestor", args.candidate_sha, head_sha], check=False
    ).returncode
    report["git"] = {
        "candidate_sha": args.candidate_sha,
        "base_sha": base_sha,
        "head_sha": head_sha,
        "merge_base_sha": merge_base_sha,
        "candidate_ancestor_of_head": ancestry_exit == 0,
    }
    report["runtime_authorized"] = False
    report["deployment_authorized"] = False
    report["limitations"] = [
        "Manual accessibility evidence is recorded by reference only; this harness does not invent human observations."
    ]
    report["verdict"] = "REVISE" if errors else "candidate_evidence_complete"
    report["content_hash"] = canonical_hash(report)

    output_path = args.output or (repo / "evals/intent-shaper/conformance-results/qis-014.generated-ui-gate.json")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(report, indent=2) + "\n")

    runtime_scope_report = {
        "schema_version": "qis-018.runtime-scope.v1",
        "issue_ref": ISSUE_REF,
        "suite_id": runtime_scope_suite["suite_id"],
        "status": "passed" if not runtime_scope_errors else "failed",
        "fixtures_passed": sum(1 for result in runtime_scope_results if result["passed"]),
        "fixtures_total": len(runtime_scope_results),
        "reason_codes_total": len(REASON_CODES),
        "repository_grant": repository_grant,
        "decision_request": decision_request,
        "verdict": "BLOCKED_PENDING_HUMAN_DECISION" if decision_request else "GRANT_VERIFIED_NO_RUNTIME_INSTALLED",
        "runtime_authorized": False,
        "generated_ui_authorized": False,
        "deployment_authorized": False,
        "limitations": [
            "Fixture grants, approvals, and prerequisite evidence are synthetic; the evaluator never authenticates approved_by.",
            "No runtime, database, feature flag, credential, deployment, or schedule is created or enabled.",
        ],
        "git": report["git"],
        "results": runtime_scope_results,
        "errors": runtime_scope_errors,
    }
    runtime_scope_report["content_hash"] = canonical_hash(runtime_scope_report)
    runtime_scope_path = args.runtime_scope_output or (repo / RUNTIME_SCOPE_OUTPUT)
    runtime_scope_path.parent.mkdir(parents=True, exist_ok=True)
    runtime_scope_path.write_text(json.dumps(runtime_scope_report, indent=2) + "\n")

    print(
        json.dumps(
            {
                **{
                    key: report[key]
                    for key in (
                        "status",
                        "sample_valid",
                        "policy_valid",
                        "generated_ui_receipt_schema_valid",
                        "runtime_scope_valid",
                        "fixtures_passed",
                        "fixtures_total",
                        "content_hash",
                    )
                },
                "runtime_scope_verdict": runtime_scope_report["verdict"],
            },
            indent=2,
        )
    )
    return 1 if errors else 0


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    raise SystemExit(main())
