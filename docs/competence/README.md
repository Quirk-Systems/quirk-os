# Quirk heterogeneous competence — QCOMP-001

Status: **candidate / non-operative**. Version 0.1.0. Authority effect: none.

User-stated objective, 2026-12-05: orchestrate heterogeneous forms of competence and earn applicability through demonstrated usefulness; recognize where expensive or artificial reasoning ceases to be necessary.

This pack proposes a selection architecture and implements a deliberately synthetic, pure, provider-independent reference selector. It performs no external actions, admits no providers and makes no production claims. The baseline is `80f53905f793751aa47ed4093d5dd035cab608ff`.

## Files and commands

- [Classifications](taxonomy.json), [contracts and process](CONTRACTS.md), [design tokens](design-tokens.json), [experiments](EXPERIMENTS.md).
- [Input schema](../../schemas/competence-selection-candidate.schema.json), [selector](../../scripts/competence/selector.mjs).
- [Synthetic fixture](../../evals/competence/fixture.mjs), [conformance](../../evals/competence/conformance.mjs), [example candidate receipt](../../examples/competence/synthetic-selection.json).
- [Prompt draft](../../prompts/competence-selection-candidate.md), [candidate decision](../../decisions/QCOMP-001-competence-selection-candidate.md), [changelog](../../docs/changelog/2026-12-05-qcomp-001.md).

From the repository root with Node.js 20+:

```sh
node evals/competence/conformance.mjs
```

No dependencies, model credentials, network access, or changes to existing registries are needed. The module is a pure ECMAScript function; Node is only the proposed test host. No workflow has been enabled. See the author's synthetic verification record before claiming any result. The whole existing Python suite is not part of this result.

## Reuse and boundary

- [Golden Project Pack](../golden-project-pack/README.md): canonical/runtime/projection/work planes, mutation receipts and outcomes.
- [Agent contract](../../agents/README.md): a competent provider need not be an agent; conformance never activates one.
- [Human Capability Card](../golden-project-pack/HUMAN-CAPABILITY-CARD-CONTRACT.md): L4, generic contract only; no person record, raw source, or private profile belongs here.
- [Distillation Synthesizer](../../skills/quirk-distillation-synthesizer/SKILL.md) and [Evidence Instrumenter](../../skills/quirk-evidence-instrumenter/SKILL.md): preserved uncertainty and evidence. No changes to their manifests.
- [ADR-0002](../../decisions/ADR-0002-manifest-approval-trust-root.md): exact-head scoped human review and protected host remain outside this candidate.
- [Chambered Workbench](../product/chambered-workbench/ROADMAP.md): candidate UI separates evidence, state and authority.

The selector does not validate authenticity, compute hashes, verify access rights, measure performance, execute a provider, maintain a durable ledger, or test independent human ability. Live input is intentionally rejected; a future protected resolver must verify evidence, current restrictions, subject digests, permitted use, revocation and freshness. Do not pass live data disguised as synthetic. The user can review this PR independently; no merge, deployment or Canon promotion is implied.
