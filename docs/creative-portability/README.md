# Creative Package — candidate operational contract v0.1

Status: candidate / local reference check; authority effect: none. This is not an admitted capability, a format converter, a release gate, or a new canonical asset type.

## Ownership and boundaries

Quirk Core owns shared invariants; the organization interoperability practice governs source, evidence, decision and authority separation. Quirk OS provides the candidate schema and inspection mechanism here. Creative projects own native source and authored protected choices. The manifest complements existing artifact, asset, media-derivative and source-binding contracts; it neither replaces them nor promotes a produced artifact to an admitted asset. Rights declarations and evidence locators are untrusted assertions until independently resolved.

## Package and process

Keep native source; use OpenUSD for editable composition where appropriate and glTF/GLB for runtime delivery. Keep behavior, expression, provenance and loss evidence separately as needed. Each listed file is SHA-256-bound. Each target declares six dimensions (asset, composition, behavior, expression, intent, capability), every protected choice, and a reason for each observation. Preserved claims require an evidence reference; an omitted or unknown dimension cannot silently pass. Not-applicable is itself a declared observation for review; it is never valid for a protected choice. A known nonprotected loss is disclosed for human disposition, not silently waived.

Run with the existing requirements-evals.txt dependency set:

    python scripts/validate_creative_package.py /path/to/package
    python -m unittest discover -s tests -p 'test_creative_package.py' -v

Output is a local inspection record, not a governed receipt. Exit 1 is HOLD. Exit 0 is REVIEW_REQUIRED, not admission or semantic PASS. A real governed receipt must separately bind source revision, target bytes, converter and versions, configuration, target/runtime versions, independently observed tests, original protected-choice inventory, observed losses and reviewer disposition. The validator never invokes a converter, accesses the network, interprets glTF/USD graphs, executes behaviors, or changes files. A hash check proves only the bytes read.

## QCP-001 proof gates

1. Independent source and rights review; original synthetic character first.
2. Native source plus USD composition with references/variants and GLB derivative. Pin tools and extensions; record unsupported features and external dependencies.
3. Khronos glTF validator and appropriate OpenUSD checks, including dependency closure and malformed/hostile assets in an isolated, resource-limited runner.
4. Compare authored transforms, material/animation/rig fidelity, coordinate units, timing and identity in at least two independently implemented runtimes. Include deliberate nonprotected loss.
5. Exercise 11 behavior/choice cases (including no-demand performance, refusal, stillness, voluntary action, no implicit escalation, unsupported extension, restart, identity, variant choice, export/import, independent resumption). No actual runtime proof yet.
6. Resolve evidence refs against immutable source receipts, check trusted baseline for omitted or redefined protected choices, and obtain exact-action human approval separately for any side effect.

## Limits before integration

This local reference assumes a stable, trusted local directory during inspection (not a hostile concurrently modified filesystem). It checks listed files only; undeclared references inside assets, package closure, budgets for asset size and parse safety, cryptographic identity authenticity, license verification, actual semantics and receipt resolution are not implemented. Do not use it as an upload security boundary or execution/publish gate. No engine, CI or production deployment was exercised. Candidate only; no existing schema changed.
