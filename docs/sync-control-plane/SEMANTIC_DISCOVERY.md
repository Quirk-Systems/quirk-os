# QTAX-EXP-001 — Cross-domain semantic survival

**Disposition:** owner accepted the architectural direction and requested implementation on 2026-12-05. Candidate source only; no Canon, production admission, access grant, or deployment effect.

## Objective

An intelligence discovered in one domain should become discoverable in another without losing its original meaning, provenance, restrictions or uncertainty. Shared semantics do not require a single taxonomy or runtime.

## Ownership and reuse

- Organization concept registry and compiler: Quirk-Systems/.github at 45abd75aeea6681f0b3b04fa63e865037620e474; do not duplicate or amend its canonical IDs here.
- Quirk Core at b3162b0cd6dcc6c07570f240ca33c711ed860f0b; frozen contracts unchanged.
- Quirk OS base: 80f53905f793751aa47ed4093d5dd035cab608ff; reuse Sync Control Plane interoperability seams, strict JSON parser, label-foundry candidate ("labels describe; policies decide"), and the existing unittest conformance lane.

## Contract

The portable catalog is ordinary UTF-8 JSON with versioned source records and separate typed mappings. Source identity/version, original taxonomy, meaning, provenance, ownership status and references, scoped restrictions and obligations, uncertainty, evidence and applicability remain intact. Unknown ownership is explicit; a declared verified status is not independent proof. Eight domain types and eight relationship types are supported. A new mapping cannot overwrite the source. Exact-version lookup has no transitive inference. False literal equivalence and conflicting duplicate mappings fail closed; incompatible and unresolved mappings return hold, never applicability. Every result has authority_effect=none, including exact equivalence. The target taxonomy is descriptive, not an authorization source.

A trusted host must resolve the caller and purpose independently, supply an independently pinned SHA-256, enforce source access and external-disclosure policy, and never expose the complete private catalog to untrusted clients. The discovery scope tuples are additional deny-by-default filters, not authenticated permissions. A digest is integrity, not authenticity or source truth. The candidate has no execution function. Restriction, mapping and record fields are closed; use a new explicitly versioned contract for evolution. No implicit migration, status promotion, or authority expansion.

The reference functions support append-only version proposals, selective JSON export with a separate transfer receipt, federated discovery across independently pinned catalogs with conflict rejection, and explicitly composable same-target pairs as review candidates only. All are local pure-data operations. No external adapter, write, automatic admission, or independent trust root is introduced.

## Trial

One real documented source: the pinned semantic-label-foundry candidate skill. Three synthetic target taxonomies (agent control, commerce review, arcade rules) demonstrate candidate discovery. Commerce refund classification is deliberately not authorization. These are illustrative mappings, not verified installed taxonomies or a claim that refund/arcade workflows exist. The complete source snapshot is portable; no source connection is required to query the fixture. Simulated disappearance is not a real system removal.

## Acceptance and rollout

| Criterion | Evidence required |
| --- | --- |
| 1 register existing intelligence | source snapshot and pinned provenance |
| 2 discover through three taxonomies | focused test |
| 3 retain provenance and ownership | source snapshot retains provenance, explicit unknown ownership and rights obligations; independently verified ownership record still required |
| 4 preserve restrictions and uncertainty | focused tests |
| 5 reject false equivalence | focused test |
| 6 reject semantic escalation | focused tests |
| 7 useful cross-domain application | descriptive commerce example only; real human usefulness trial still required |
| 8 independent readable export | portable selective JSON export and scoped transfer receipt tests; host disclosure authorization and adapter still required |
| 9 source disappearance | simulated offline test; live disappearance trial still required |
| 10 reconstruct meaning | offline exact-source comparison |
| 11 human fidelity review | pending independent human review |

Run:
```sh
python -m unittest discover -s tests -p 'test_semantic_discovery.py' -v
python -m unittest discover -s tests -p 'test_*.py' -v
```

CI configuration is not a passed check. Require exact-head results and independent review before merge. The shared catalog reader is the first bounded implementation, not an installed federation. Follow-on: establish independently verified ownership/rights and explicit mapping review receipts; bind registry and versioned taxonomy projections; integrate the local selective export, federated discovery and recombination-review primitives with trusted hosts; inventory each application, agent, skill, plugin, service, framework, resource and experience and add version-pinned adapters with positive/negative tests; test real cross-domain usefulness and source disappearance; obtain independent human fidelity verification. No new repository or canonical nouns are required by this candidate.
