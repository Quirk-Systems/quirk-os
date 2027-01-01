"""Default-deny evaluator for personalization RuntimeScopeGrant (QIS-018).

The evaluator authorizes only the exact, content-addressed scope named by a
schema-valid grant whose prerequisite evidence still verifies. Every other input
is denied with sorted reason codes. It installs no runtime, reads no personal
data, and never authenticates the approval string it checks.
"""

from __future__ import annotations

import hashlib
import json
import math
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

from jsonschema import Draft202012Validator, FormatChecker

REPO_ROOT = Path(__file__).resolve().parents[2]
SCHEMA_PATH = REPO_ROOT / "schemas/runtime-scope-grant.schema.json"
GRANT_PATH = "policies/personalization-runtime-scope-grant.json"
ISSUE_REF = "Quirk-Systems/quirk-os#31"
SUBJECT_MANIFEST_KEY = "skill.quirk-intent-shaper"

ADMISSION_AUTHORITY = "human.bryan"
REQUIRED_GATES = ("QIS-012", "QIS-013", "QIS-014", "QIS-015", "QIS-016", "QIS-017")
WILDCARD_SCOPES = frozenset({"global", "all", "any", "everything"})
AUTHORITY_LADDER = ("observe", "infer", "propose", "execute_reversible", "enforce_invariant", "execute_protected")
GRANTABLE_CEILINGS = ("observe", "infer", "propose")
EVIDENCE_CLASSES = (
    "explicit_current",
    "purpose_scoped_setting",
    "explicit_saved",
    "observed",
    "inferred",
    "imported",
)
GRANTABLE_SINKS = ("personalization_plan_candidate", "adaptation_proposal", "feedback_receipt")
PROTECTED_SINKS = ("memory", "settings", "canon", "deployment")
GRANTABLE_ACTIONS = (
    "read_preferences",
    "read_profile",
    "read_persona",
    "read_history",
    "compile_personalization_plan",
    "propose_preference",
    "emit_feedback_receipt",
)
PROTECTED_ACTIONS = (
    "persist_preference",
    "update_memory",
    "change_settings",
    "write_canon",
    "confirm_persona",
    "activate_skill",
    "deploy_generated_ui",
)

GRANT_REASON_CODES = (
    "GRANT_MISSING",
    "GRANT_SCHEMA_INVALID",
    "GRANT_HASH_DRIFT",
    "WILDCARD_SCOPE",
    "EMPTY_SCOPE",
    "SCOPE_EXCLUSION_CONFLICT",
    "SELF_APPROVAL",
    "CANDIDATE_SELF_PROMOTION",
    "APPROVER_NOT_ADMISSION_AUTHORITY",
    "DECISION_EVIDENCE_MISSING",
    "GRANT_NOT_YET_VALID",
    "GRANT_EXPIRED",
    "GRANT_REVOKED",
    "PREREQUISITE_NOT_PINNED",
    "PREREQUISITE_EVIDENCE_MISSING",
    "PREREQUISITE_EVIDENCE_DRIFT",
    "PREREQUISITE_EVIDENCE_FAILING",
)
REQUEST_REASON_CODES = (
    "REQUEST_SCHEMA_INVALID",
    "SUBJECT_MISMATCH",
    "SUBJECT_HASH_DRIFT",
    "PURPOSE_EXCLUDED",
    "SCOPE_NOT_GRANTED",
    "EVIDENCE_CLASS_NOT_GRANTED",
    "SOURCE_ADAPTER_NOT_GRANTED",
    "SINK_NOT_GRANTED",
    "ACTION_NOT_GRANTED",
    "PROTECTED_ACTION_REQUESTED",
    "ENVIRONMENT_NOT_GRANTED",
    "MODEL_NOT_GRANTED",
    "TOOL_NOT_GRANTED",
    "AUTHORITY_CEILING_EXCEEDED",
    "GENERATED_UI_NOT_GRANTED",
    "RATE_LIMIT_EXCEEDED",
    "COST_CEILING_EXCEEDED",
    "STOP_CONDITION_TRIGGERED",
)
REASON_CODES = GRANT_REASON_CODES + REQUEST_REASON_CODES


def load_schema() -> dict[str, Any]:
    return json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))


def canonical_grant_payload(grant: Mapping[str, Any]) -> bytes:
    value = {key: item for key, item in grant.items() if key != "grant_hash"}
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def grant_hash(grant: Mapping[str, Any]) -> str:
    return hashlib.sha256(canonical_grant_payload(grant)).hexdigest()


def _definition_schema(schema: Mapping[str, Any], name: str) -> dict[str, Any]:
    return {"$schema": schema["$schema"], "$defs": schema["$defs"], "$ref": f"#/$defs/{name}"}


def _has_nonfinite(value: Any) -> bool:
    if isinstance(value, float):
        return not math.isfinite(value)
    if isinstance(value, Mapping):
        return any(_has_nonfinite(item) for item in value.values())
    if isinstance(value, list):
        return any(_has_nonfinite(item) for item in value)
    return False


def _schema_errors(instance: Any, schema: Mapping[str, Any]) -> list[str]:
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    errors = [
        f"{'/'.join(str(part) for part in error.absolute_path) or '<root>'}: {error.message}"
        for error in sorted(validator.iter_errors(instance), key=lambda item: [str(p) for p in item.absolute_path])
    ]
    if _has_nonfinite(instance):
        errors.append("<root>: non-finite JSON number")
    return errors


def grant_schema_errors(grant: Any, schema: Mapping[str, Any] | None = None) -> list[str]:
    return _schema_errors(grant, schema or load_schema())


def request_schema_errors(request: Any, schema: Mapping[str, Any] | None = None) -> list[str]:
    return _schema_errors(request, _definition_schema(schema or load_schema(), "request"))


def decision_request_schema_errors(value: Any, schema: Mapping[str, Any] | None = None) -> list[str]:
    return _schema_errors(value, _definition_schema(schema or load_schema(), "decision_request"))


def _parse_time(value: str) -> datetime:
    normalized = value[:-1] + "+00:00" if value.endswith(("Z", "z")) else value
    return datetime.fromisoformat(normalized)


def _isoformat(value: datetime) -> str:
    return value.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _principal_name(principal: str) -> str:
    return principal.split(".", 1)[1] if "." in principal else principal


def _repository_file_exists(repo_root: Path, path: str) -> bool:
    root = repo_root.resolve()
    if Path(path).is_absolute():
        return False
    resolved = (root / path).resolve()
    return resolved.is_relative_to(root) and resolved.is_file()


def _raw_scope_codes(grant: Mapping[str, Any]) -> set[str]:
    """Classify scope breadth even when the grant also fails schema validation."""

    scope = grant.get("scope")
    purposes = scope.get("purpose_partitions") if isinstance(scope, Mapping) else None
    if not isinstance(purposes, list):
        return set()
    codes: set[str] = set()
    if not purposes:
        codes.add("EMPTY_SCOPE")
    if any(isinstance(item, str) and ("*" in item or item in WILDCARD_SCOPES) for item in purposes):
        codes.add("WILDCARD_SCOPE")
    return codes


def _prerequisite_states(
    grant: Mapping[str, Any], observed: Mapping[str, Any]
) -> tuple[dict[str, str], set[str]]:
    codes: set[str] = set()
    states = {gate: "not_pinned" for gate in REQUIRED_GATES}
    pinned: dict[str, Mapping[str, Any]] = {}
    for item in grant["prerequisites"]:
        if item["gate"] in pinned:
            codes.add("PREREQUISITE_NOT_PINNED")
        pinned[item["gate"]] = item
    for gate in REQUIRED_GATES:
        expected = pinned.get(gate)
        if expected is None:
            codes.add("PREREQUISITE_NOT_PINNED")
            continue
        actual = observed.get(gate)
        if not isinstance(actual, Mapping):
            states[gate] = "missing"
            codes.add("PREREQUISITE_EVIDENCE_MISSING")
        elif actual.get("sha256") != expected["evidence_sha256"]:
            states[gate] = "drift"
            codes.add("PREREQUISITE_EVIDENCE_DRIFT")
        elif actual.get("verdict") != "PASS":
            states[gate] = "failing"
            codes.add("PREREQUISITE_EVIDENCE_FAILING")
        else:
            states[gate] = "verified"
    return states, codes


def evaluate_grant(
    grant: Any,
    *,
    as_of: datetime,
    observed_prerequisites: Mapping[str, Any],
    schema: Mapping[str, Any] | None = None,
    repo_root: Path = REPO_ROOT,
) -> dict[str, Any]:
    """Return grant-level reason codes; a grant alone never authorizes a request."""

    schema = schema or load_schema()
    states = {gate: "not_pinned" for gate in REQUIRED_GATES}
    if not isinstance(grant, Mapping):
        return {"codes": {"GRANT_MISSING"}, "schema_errors": [], "grant_hash": None, "prerequisites": states}

    codes = _raw_scope_codes(grant)
    errors = grant_schema_errors(grant, schema)
    if errors:
        codes.add("GRANT_SCHEMA_INVALID")
        return {"codes": codes, "schema_errors": errors, "grant_hash": None, "prerequisites": states}

    computed_hash = grant_hash(grant)
    if grant["grant_hash"] != computed_hash:
        codes.add("GRANT_HASH_DRIFT")

    scope = grant["scope"]
    if set(scope["purpose_partitions"]) & set(scope["exclusions"]):
        codes.add("SCOPE_EXCLUSION_CONFLICT")

    decision = grant["decision"]
    if decision["requested_by"] == decision["approved_by"]:
        codes.add("SELF_APPROVAL")
    if _principal_name(decision["approved_by"]) == _principal_name(grant["subject"]["manifest_key"]):
        codes.add("CANDIDATE_SELF_PROMOTION")
    if decision["approved_by"] != ADMISSION_AUTHORITY:
        codes.add("APPROVER_NOT_ADMISSION_AUTHORITY")
    if not all(_repository_file_exists(repo_root, ref) for ref in decision["evidence_refs"]):
        codes.add("DECISION_EVIDENCE_MISSING")

    validity = grant["validity"]
    if _parse_time(validity["valid_from"]) > as_of:
        codes.add("GRANT_NOT_YET_VALID")
    if _parse_time(validity["expires_at"]) <= as_of:
        codes.add("GRANT_EXPIRED")
    if validity["revoked_at"] is not None and _parse_time(validity["revoked_at"]) <= as_of:
        codes.add("GRANT_REVOKED")

    states, prerequisite_codes = _prerequisite_states(grant, observed_prerequisites)
    codes |= prerequisite_codes
    return {"codes": codes, "schema_errors": [], "grant_hash": computed_hash, "prerequisites": states}


def _request_codes(grant: Mapping[str, Any], request: Mapping[str, Any]) -> set[str]:
    codes: set[str] = set()
    subject = grant["subject"]
    requested_subject = request["subject"]
    if (requested_subject["manifest_key"], requested_subject["version"]) != (subject["manifest_key"], subject["version"]):
        codes.add("SUBJECT_MISMATCH")
    if requested_subject["content_hash"] != subject["content_hash"]:
        codes.add("SUBJECT_HASH_DRIFT")

    purpose = request["purpose_partition"]
    if purpose in grant["scope"]["exclusions"]:
        codes.add("PURPOSE_EXCLUDED")
    elif purpose not in grant["scope"]["purpose_partitions"]:
        codes.add("SCOPE_NOT_GRANTED")

    if not set(request["evidence_classes"]) <= set(grant["evidence"]["evidence_classes"]):
        codes.add("EVIDENCE_CLASS_NOT_GRANTED")
    if not set(request["source_adapters"]) <= set(grant["evidence"]["source_adapters"]):
        codes.add("SOURCE_ADAPTER_NOT_GRANTED")
    if not set(request["sinks"]) <= set(grant["outputs"]["sinks"]):
        codes.add("SINK_NOT_GRANTED")

    actions = set(request["actions"])
    if actions & set(PROTECTED_ACTIONS):
        codes.add("PROTECTED_ACTION_REQUESTED")
    if not (actions - set(PROTECTED_ACTIONS)) <= set(grant["outputs"]["actions"]):
        codes.add("ACTION_NOT_GRANTED")

    execution = grant["execution"]
    if request["environment"] != execution["environment"]:
        codes.add("ENVIRONMENT_NOT_GRANTED")
    if request["model_ref"] not in execution["model_refs"]:
        codes.add("MODEL_NOT_GRANTED")
    if not set(request["tool_refs"]) <= set(execution["tool_refs"]):
        codes.add("TOOL_NOT_GRANTED")
    if AUTHORITY_LADDER.index(request["authority_ceiling"]) > AUTHORITY_LADDER.index(execution["authority_ceiling"]):
        codes.add("AUTHORITY_CEILING_EXCEEDED")
    if request["generated_ui"]:
        codes.add("GENERATED_UI_NOT_GRANTED")

    controls = grant["controls"]
    if request["invocations_in_window"] + 1 > controls["rate_limit"]["max_invocations"]:
        codes.add("RATE_LIMIT_EXCEEDED")
    if request["estimated_cost_usd"] > controls["cost_ceiling_usd"]:
        codes.add("COST_CEILING_EXCEEDED")
    if request["triggered_stop_conditions"]:
        codes.add("STOP_CONDITION_TRIGGERED")
    return codes


def evaluate_runtime_scope(
    grant: Any,
    request: Any,
    *,
    as_of: datetime,
    observed_prerequisites: Mapping[str, Any] | None = None,
    repo_root: Path = REPO_ROOT,
) -> dict[str, Any]:
    """Authorize one request only when it fits the exact grant; otherwise deny."""

    schema = load_schema()
    grant_result = evaluate_grant(
        grant,
        as_of=as_of,
        observed_prerequisites=dict(observed_prerequisites or {}),
        schema=schema,
        repo_root=repo_root,
    )
    codes: set[str] = set(grant_result["codes"])
    request_errors: list[str] = []
    if grant_result["grant_hash"] is not None:
        request_errors = request_schema_errors(request, schema)
        if request_errors:
            codes.add("REQUEST_SCHEMA_INVALID")
        else:
            codes |= _request_codes(grant, request)

    authorized = not codes
    return {
        "status": "authorized" if authorized else "denied",
        "reason_codes": sorted(codes),
        "grant_id": grant.get("grant_id") if isinstance(grant, Mapping) else None,
        "grant_hash": grant_result["grant_hash"],
        "authorized_scope": _authorized_scope(request) if authorized else None,
        "prerequisites": grant_result["prerequisites"],
        "schema_errors": grant_result["schema_errors"] + request_errors,
        "approval_authenticated": False,
        "generated_ui_authorized": False,
        "runtime_effect": "none",
        "evaluated_at": _isoformat(as_of),
    }


def _authorized_scope(request: Mapping[str, Any]) -> dict[str, Any]:
    scope = deepcopy(dict(request))
    for key in ("actor", "generated_ui", "invocations_in_window", "estimated_cost_usd", "triggered_stop_conditions"):
        scope.pop(key, None)
    return scope


def _apply_patch(document: dict[str, Any], path: list[Any], value: Any) -> None:
    if not path:
        raise ValueError("patch path must not be empty")
    target: Any = document
    for key in path[:-1]:
        if not isinstance(target, dict) or key not in target:
            raise ValueError(f"patch path does not exist in base_input: {path}")
        target = target[key]
    if not isinstance(target, dict):
        raise ValueError(f"patch parent is not an object: {path}")
    target[path[-1]] = deepcopy(value)


def materialize_cases(suite: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Expand ``base_input`` plus one patch per case into evaluable fixtures."""

    base = suite["base_input"]
    cases: list[dict[str, Any]] = []
    for case in suite["cases"]:
        if set(case) != {"id", "name", "operation", "patch", "reseal_grant", "expected"}:
            raise ValueError(f"{case.get('id')}: unexpected or missing fixture fields")
        payload = deepcopy(base)
        patch = case["patch"]
        if patch is not None:
            if set(patch) != {"path", "value"}:
                raise ValueError(f"{case['id']}: patch must contain only path and value")
            _apply_patch(payload, list(patch["path"]), patch["value"])
        if case["reseal_grant"]:
            if not isinstance(payload.get("grant"), dict):
                raise ValueError(f"{case['id']}: cannot reseal a missing grant")
            payload["grant"]["grant_hash"] = grant_hash(payload["grant"])
        cases.append(
            {
                "id": case["id"],
                "name": case["name"],
                "operation": case["operation"],
                "input": payload,
                "expected": deepcopy(case["expected"]),
            }
        )
    return cases


def observe_repository_prerequisites(grant: Mapping[str, Any], repo_root: Path = REPO_ROOT) -> dict[str, Any]:
    """Resolve pinned prerequisite evidence from repository files.

    No repository evidence type can satisfy a gate yet: the only envelope,
    qis-evidence-envelope.v1, pins gate_satisfaction_allowed to false and is not
    bound to a gate. Every resolved file is therefore reported NOT_GATE_EVIDENCE,
    which the evaluator treats as failing, until Bryan admits a gate-bound type.
    """

    observed: dict[str, Any] = {}
    for item in grant.get("prerequisites", []):
        path = str(item.get("evidence_ref", ""))
        if not _repository_file_exists(repo_root, path):
            continue
        payload = (repo_root / path).read_bytes()
        observed[str(item.get("gate"))] = {
            "sha256": hashlib.sha256(payload).hexdigest(),
            "verdict": "NOT_GATE_EVIDENCE",
        }
    return observed


def runtime_manifest_present(repo_root: Path = REPO_ROOT) -> bool:
    for directory in ("skills", "agents"):
        for path in sorted((repo_root / directory).rglob("*.json")):
            try:
                document = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, UnicodeDecodeError, json.JSONDecodeError):
                continue
            if (
                isinstance(document, dict)
                and document.get("schema_version") == "runtime-manifest.v2"
                and document.get("manifest_key") == SUBJECT_MANIFEST_KEY
            ):
                return True
    return False


REQUIRED_DECISIONS: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    ("subject.content_hash", "Which admitted Intent Shaper runtime manifest version and content hash does the grant bind?", ()),
    ("scope.purpose_partitions", "Which purpose partitions may personalization run within? Wildcards and 'global' are refused.", ()),
    ("scope.exclusions", "Which purpose partitions are explicitly excluded?", ()),
    ("evidence.evidence_classes", "Which evidence classes may be read?", EVIDENCE_CLASSES),
    ("evidence.source_adapters", "Which named source adapters may supply that evidence?", ()),
    ("outputs.sinks", "Which candidate sinks may receive outputs?", GRANTABLE_SINKS),
    ("outputs.actions", "Which non-protected actions are permitted?", GRANTABLE_ACTIONS),
    ("execution.environment", "Which single environment may run the scope?", ()),
    ("execution.model_refs", "Which model references are permitted?", ()),
    ("execution.tool_refs", "Which tool references are permitted, if any?", ()),
    ("execution.authority_ceiling", "What is the authority ceiling?", GRANTABLE_CEILINGS),
    ("validity.expires_at", "When does the grant start and expire?", ()),
    ("controls.rate_limit", "What invocation limit and window apply?", ()),
    ("controls.cost_ceiling_usd", "What cost ceiling in USD applies?", ()),
    ("controls.stop_conditions", "Which stop conditions halt the scope?", ()),
    ("controls.rollback_ref", "Which rollback procedure applies?", ()),
    ("controls.audit.audit_sink", "Which audit sink receives the required receipts?", ()),
    ("prerequisites", "Which passing evidence file and SHA-256 does each prerequisite gate accept?", REQUIRED_GATES),
    ("decision.approved_by", "Approve, revise, or reject the grant.", (ADMISSION_AUTHORITY,)),
)


def build_decision_request(
    reason_codes: list[str],
    prerequisite_states: Mapping[str, str],
    *,
    manifest_present: bool,
    grant_path: str = GRANT_PATH,
) -> dict[str, Any]:
    return {
        "schema_version": "runtime-scope-decision-request.v1",
        "kind": "RuntimeScopeDecisionRequest",
        "issue_ref": ISSUE_REF,
        "status": "blocked",
        "decider": ADMISSION_AUTHORITY,
        "grant_path": grant_path,
        "reason_codes": sorted(set(reason_codes)),
        "subject": {"manifest_key": SUBJECT_MANIFEST_KEY, "runtime_manifest_present": manifest_present},
        "required_decisions": [
            {"field": field, "question": question, "allowed_values": list(values)}
            for field, question, values in REQUIRED_DECISIONS
        ],
        "prerequisites": [{"gate": gate, "state": prerequisite_states.get(gate, "not_pinned")} for gate in REQUIRED_GATES],
        "authority_effect": "none",
    }
