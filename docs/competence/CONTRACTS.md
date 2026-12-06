# Competence contracts and selection process

Candidate vocabulary, not a replacement for existing runtime manifests, receipts, skill IDs or approval trust root.

| Contract | Status | Required boundary |
| --- | --- | --- |
| CompetenceDescriptor | implemented synthetic input shape | Stable ID, revision, provider kind, capability/domain, provenance, restrictions and uncertainty. |
| CompetenceEvidence | implemented synthetic input shape | Exact subject revision, domain/capability/profile/context/goal, observation and expiry, sample size, conservative quality and retention intervals, cost/effort/latency, provenance and restrictions. |
| CompetenceSelection | implemented synthetic reference | Filter applicability, evidence and constraints; propose only a unique nondominated candidate; otherwise hold. |
| CompetenceReceipt | implemented in-memory selection observation | Preserve compared inputs and blockers, never an execution or authorization receipt. |
| CompetenceSubstitution | proposed | Compare incumbent and replacement on the same profile, verify restrictions and uncertainty, rehearse reversal, revalidate authority separately. |
| CompetenceComposition | proposed | Bind component identities/versions, dependency edges and constraints; verify composed behavior, do not infer whole-system reliability from component scores. |
| CompetenceDistillation | proposed | Preserve original reasoning/provenance, identify exception conditions, test method and escalation path independently. Reuse existing distillation skill. |
| CompetenceTransfer | proposed | Verify unassisted human or independent-system performance; preserve consent and rights; distinguish delivered vs developed ability. |
| CompetenceRetirement | proposed | Record dependents and rollback conditions, test disappearance and reopening criteria, require scoped human approval for consequential changes. |

## Selection

```text
Human objective -> task profile -> candidate discovery -> external evidence resolution (not built)
  -> synthetic comparison in this pack
  -> applicable? comparable? fresh? sufficient evidence? restrictions reviewed?
  -> hard quality / retained capability / cost / effort / latency bounds
  -> nondominated set -> unique candidate PROPOSED | tradeoff or no eligible candidate HELD
  -> independent authorization and execution (not built)
  -> observed result, reassessment, distillation or retirement (not built)
```

No preferential AI weight. Quality and retention are integer basis points; lower interval bounds are compared, not confidence claims. Cost is integer micro-USD; human time seconds; latency milliseconds. All metrics are synthetic inputs and must use the same evaluation profile and measurement method. Cost/effort/latency are point estimates here, not confidence intervals. Exact profile/context matching is a deliberately narrow transfer rule. Unreviewed restriction IDs hold; review markers are *not* consent or access grants. Multiple fresh comparable records hold rather than choose a flattering result. Stale or mismatched evidence is not a performance failure; it is an evidence gap. Retention is a hard threshold and optimization dimension only for development goals. Development practice time is bounded but not minimized.

## Error and event vocabulary

| Code/event | Meaning |
| --- | --- |
| INVALID_SHAPE / INCONSISTENT_EVIDENCE / UNBOUND_PROVIDER_REVISION | Reject malformed or internally inconsistent synthetic input. |
| DUPLICATE_PROVIDER_ID / DUPLICATE_EVIDENCE_ID | Reject ambiguous identity. |
| NOT_APPLICABLE / NO_COMPARABLE_EVIDENCE / STALE_OR_FUTURE_EVIDENCE / AMBIGUOUS_EVIDENCE | Candidate cannot earn recommendation under this request. |
| RESTRICTION_REVIEW_REQUIRED / INSUFFICIENT_SAMPLES | Hold candidate pending review or evidence. |
| QUALITY_FLOOR / RETAINED_CAPABILITY_FLOOR / COST_CEILING / HUMAN_EFFORT_CEILING / LATENCY_CEILING | Constraint failure. |
| RETENTION_THRESHOLD_REQUIRES_DEVELOP_GOAL / DEVELOP_GOAL_REQUIRES_RETENTION_THRESHOLD | Refuse incompatible task intent. |
| competence.selection.proposed / competence.selection.held / competence.selection.invalid | Selection observation only; not execution events. |

Unknown field, mode or provider kind fails closed in v0.1. Extend classification through a versioned change, not arbitrary free text. Provider kind is independent of capability and outcome kind. The selector has no dispatch or tool hook. Real evidence verification, expiry/revocation at action time, privacy review, immutable storage and cross-provider atomicity are explicitly deferred.
