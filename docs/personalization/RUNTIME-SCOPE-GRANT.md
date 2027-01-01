# Personalization RuntimeScopeGrant (QIS-018)

Status: **CANDIDATE**. Issue: Quirk-Systems/quirk-os#31. This contract grants nothing.
It defines how a future personalization runtime is limited. Bryan remains the only admission authority.

## Current decision: blocked

`python scripts/validate_intent_shaper.py --repo . --output evals/intent-shaper/conformance-results.json`
writes `evals/intent-shaper/conformance-results/qis-018.runtime-scope.json`. Today it reports
`BLOCKED_PENDING_HUMAN_DECISION` for these reasons:

- `policies/personalization-runtime-scope-grant.json` does not exist (`GRANT_MISSING`);
- the repository has no Intent Shaper runtime manifest, so the grant has no subject hash to bind;
- no passing evidence is pinned for the QIS-012 to QIS-017 prerequisites.

The report embeds a typed `RuntimeScopeDecisionRequest`. It lists the exact fields Bryan must decide:
the subject, purposes and exclusions, evidence classes and adapters, sinks, actions, environment,
models, tools, ceiling, validity, rate, cost, stop, rollback, audit, prerequisite evidence, and approval.
Copilot cannot invent any of those answers.

## Contract layers

| Layer | Path | Role |
| --- | --- | --- |
| Canonical | `schemas/runtime-scope-grant.schema.json` | Grant, request and decision-request shapes. Closed enums; unexpected fields fail. |
| Canonical | `schemas/runtime-manifest.schema.json` | Adds the `personalization` domain. An active personalization manifest must carry `admission.authority_grant_ref` matching `grant.personalization.*`. |
| Runtime | `scripts/intent_shaper/runtime_scope.py` | Pure default-deny evaluator. It reads no personal data and installs nothing. |
| Evidence | `evals/intent-shaper/runtime-scope-cases.json` | One synthetic positive grant, plus adversarial cases that each apply a single patch. |
| Evidence | `tests/test_intent_shaper.py` (`RuntimeScopeGrantTests`) | Checks that schema and evaluator vocabulary match, every reason code has a case, and the repository resolver and manifest rule work. |
| Projection | `.github/workflows/intent-shaper-conformance.yml` | Uploads the `qis-018-runtime-scope-<sha>` artifact with `if: always()`; the job fails if the file is missing. |

`grant_hash` is the SHA-256 of the grant's canonical JSON (sorted keys, compact separators, UTF-8) with `grant_hash` omitted.
The grant pins the runtime manifest's `content_hash`. The manifest field set is unchanged, so hash profile
`runtime-manifest-content.v1` is unaffected.

## Reason codes

The grant is evaluated first, then the request:

- **Grant:** `GRANT_MISSING`, `GRANT_SCHEMA_INVALID`, `GRANT_HASH_DRIFT`, `WILDCARD_SCOPE`, `EMPTY_SCOPE`,
  `SCOPE_EXCLUSION_CONFLICT`, `SELF_APPROVAL`, `CANDIDATE_SELF_PROMOTION`, `APPROVER_NOT_ADMISSION_AUTHORITY`,
  `DECISION_EVIDENCE_MISSING`, `GRANT_NOT_YET_VALID`, `GRANT_EXPIRED`, `GRANT_REVOKED`,
  `PREREQUISITE_NOT_PINNED`, `PREREQUISITE_EVIDENCE_MISSING`, `PREREQUISITE_EVIDENCE_DRIFT`,
  `PREREQUISITE_EVIDENCE_FAILING`.
- **Request:** `REQUEST_SCHEMA_INVALID`, `SUBJECT_MISMATCH`, `SUBJECT_HASH_DRIFT`, `PURPOSE_EXCLUDED`,
  `SCOPE_NOT_GRANTED`, `EVIDENCE_CLASS_NOT_GRANTED`, `SOURCE_ADAPTER_NOT_GRANTED`, `SINK_NOT_GRANTED`,
  `ACTION_NOT_GRANTED`, `PROTECTED_ACTION_REQUESTED`, `ENVIRONMENT_NOT_GRANTED`, `MODEL_NOT_GRANTED`,
  `TOOL_NOT_GRANTED`, `AUTHORITY_CEILING_EXCEEDED`, `GENERATED_UI_NOT_GRANTED`, `RATE_LIMIT_EXCEEDED`,
  `COST_CEILING_EXCEEDED`, `STOP_CONDITION_TRIGGERED`.

A request is `authorized` only when no code applies. Even then the result reports `approval_authenticated: false`,
`generated_ui_authorized: false` and `runtime_effect: "none"`.

No repository evidence can satisfy a prerequisite yet. The only envelope type, `qis-evidence-envelope.v1`, pins
`gate_satisfaction_allowed: false` and is not bound to a gate, so the resolver reports every pinned file as
`NOT_GATE_EVIDENCE`, which is then denied as `PREREQUISITE_EVIDENCE_FAILING`. Bryan must admit a gate-bound evidence type first.
The grant file is parsed strictly: duplicate keys are rejected, and NaN or Infinity values fail schema validation.

## Who controls skills, characters, and controls

| Surface | Owner and source | What a grant may do |
| --- | --- | --- |
| Controls (grant fields) | Bryan, in the grant file | Narrow only. `global` and `*` scopes are refused, and the ceiling may not exceed `propose`. |
| Skills | `skills/registry.json` authority ceilings | Nothing. A grant never raises a skill's ceiling or activates a skill (`activate_skill` is protected). |
| Agents | `agents/registry.json` | Nothing. Agent manifests may not declare the `personalization` domain until the grant rule is mirrored in `schemas/agent-manifest.schema.json` and `validate_agents.py`. An agent or service approver is denied, and a candidate approving itself is denied. |
| Characters and personas | `policies/personalization-adaptation-policy.yaml` (`persona_is_lens_not_identity_or_authority`) | Nothing. Bryan, Brayn, BryMinn and Brayk are contexts ([change maintenance](../sync-control-plane/CHANGE-MAINTENANCE.md)). The Favor Exchange residents are invented roles ([cross-repo plan](../cross-repo/PLAN.md)). None is a principal. |
| Other Quirk repositories | Their own owners ([repository census](../cross-repo/repository-census.json)) | Nothing. This grant covers only quirk-os's Intent Shaper subject. |

Protected actions and sinks can appear in a request, so they can be denied with a reason code.
They cannot appear in a grant: `persist_preference`, `update_memory`, `change_settings`, `write_canon`,
`confirm_persona`, `activate_skill`, `deploy_generated_ui`, and the `memory`, `settings`, `canon` and `deployment` sinks.

## Known gaps

- The personalization grant-reference rule is enforced by JSON Schema only.
  `policies/manifest-admission-policy.yaml`, the Python policy in `scripts/sync_control_plane/policy.py`, and the SQL activation guard
  do not mirror it yet. Mirroring it requires policy 0.5.0 and validator review.
- `approved_by` is a string. Authenticity needs the manifest-approval attestation path.
- Fixture approvals, subject hashes and prerequisite evidence are synthetic test data, not Bryan's decision.
- No runtime, database, feature flag, credential, deployment or schedule exists. The grant file stays absent until Bryan writes it.

## Reproduce

```sh
python -m pip install --disable-pip-version-check -r requirements-evals.txt
python -m unittest tests.test_intent_shaper tests.test_qis_harness -v
python scripts/validate_intent_shaper.py --repo . --output evals/intent-shaper/conformance-results.json
```
