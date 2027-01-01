# QRE-001 — Quirk Evidence Runner

Status: candidate, synthetic-only sandbox. Does not activate any Quirk agent, grant runtime authority, modify Canon, or connect to a production service. No live tool inputs, model calls, credentials, external writes, or scheduled triggers. The workflow accepts no arguments; the test effect is a row in an isolated temporary SQLite database.

## Reproduce locally

Use Python 3.11+ in a disposable virtual environment from `sandbox/qre001`:

```sh
python -m pip install -r requirements.txt
python -m pip install PyYAML==6.0.3
python -m unittest -v runner.Acceptance
python runner.py > local-receipt.json
python preflight.py
python -m py_compile runner.py workflow.py
```

The committed receipt is a real local execution observation. The `revision` and `run_id` are null because this execution was from a local source snapshot, not a full Git checkout or Render task. `source` hashes identify the three execution files. Compare those hashes with the exact reviewed Git revision, and retain any new receipt separately from the committed baseline. The SHA-256 seal detects alterations but is not a signature or attestation. `observed_at` is the executing host clock, not independently authenticated time.

## Local Render integration gate

Use Render CLI >=2.12 and SDK pinned in requirements. Confirm the dependency install and import; never simulate a pass with a fake SDK. From the repository root, retrieve the official schema and validate:

```sh
curl -fsSL https://render.com/schema/render.yaml.json -o /tmp/render-schema.json
render blueprints validate sandbox/qre001/render.yaml
cd sandbox/qre001
python preflight.py --render-schema /tmp/render-schema.json
RENDER_GIT_COMMIT=$(git rev-parse HEAD) python runner.py --build-manifest
render workflows dev -- python workflow.py
```

In a separate shell, use `render workflows tasks list --local -o text`, then `render workflows start evidence_runner --local --input='[]' -o text`. Inspect the resulting run to terminal completion with `render workflows tasks runs show <task-run-id> --local -o json`. Verify returned receipt using `python preflight.py --receipt <receipt.json>`. Stop the dev server; remove generated `build-manifest.json`. The receipt labels SDK execution as `workflow` for both local and hosted SDK runs; it deliberately makes no hosted-execution claim. Local SDK execution can simulate a task run but cannot establish a hosted result. Archive independently retrieved provider run evidence for a hosted claim.

## Render plan and controlled invocation

- Use the `sandbox/qre001/render.yaml` Blueprint path and the isolated reviewed branch. Exactly one workflow in Ohio; no datastore, web ingress, scheduled trigger, environment group or secret injection. Set Blueprint auto-sync false; workflow auto-deploy off. Inspect the provider plan before approving and record the exact Git revision.
- Never apply a failed or unreviewed plan. Require local SDK registration/invocation and official Blueprint validation before applying. Confirm no existing resources are adopted or modified and no workspace plan upgrade is necessary.
- After approval, verify workflow registration and deployment version. Submit exactly one argument-free task run, inspect its terminal result, verify receipt schema, source digests and actual deployed commit against the independently fetched Git files, and archive the provider run ID and receipt outside transient retention. A successful task with a failed case is a failed experiment; inspect `passed` in addition to provider status.
- No promotion or automatic rerun. Stop after one attempt or failure; do not add any database, public endpoint, agent, recurring job, or API key.

## Cost controls

Flex, one attempt (zero retries), 30-second task timeout, no fanout, 16 KiB maximum serialized receipt. At published maximum flex usage ($0.40/hour) and $0.25/GB retention, the modeled task compute-plus-output ceiling is about $0.00334 for one invocation, excluding build charges, provider overhead, workspace/bandwidth/other fees. This is not a billed amount or a provider-enforced monthly budget. Operator limit: one manually triggered run; $5 proposed incremental pilot spending target. Do not trigger again without reconciling actual usage. No always-on compute. If the provider cannot respect the run policy or the required plan would add fixed fees, hold deployment.

## Acceptance and limitations

Eleven cases are fixed in `runner.py`. They exercise source-hash mismatch, exact synthetic grant, absent or mismatched action/payload/grant, expiry, explicit fixture revocation, same-key replay and payload conflict, real subprocess exit before SQLite commit and recovery, a canary in a subprocess environment, strict receipt structure and tamper detection, modeled cost/output bound, and independent-process deterministic fingerprint comparison. The suite is not a test of the Quirk OS production verifier, live revocation races, cross-container idempotency, provider logs, cloud isolation, or actual billed cost. SQLite effects are scoped to each isolated run; no exactly-once claim across Render runs. `preflight.py` verifies the narrow Blueprint shape, and optional full schema validation is distinct from provider planning.

Official references: https://render.com/docs/blueprint-spec ; https://render.com/docs/workflows-sdk-python ; https://render.com/docs/workflows-local-development ; https://render.com/docs/workflows-limits .
