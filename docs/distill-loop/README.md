# Quirk Distill Loop

Status: **candidate / non-operative**. Nothing in this pack admits a skill, grants runtime authority, or promotes Canon.

## What it is

The distill loop is the post-run flywheel. When a skill run finishes with an immutable receipt, the trigger extracts the moves that actually worked and writes them as a reusable skill package in the same `SKILL.md` + `manifest.json` format as every other package under `skills/`. The next run can pick that package up as context.

The idea is borrowed from the Hermes Agent distill loop (MIT). Hermes writes the distilled skill straight into the loadable set. Quirk cannot do that, because a skill that writes skills has no authority to make them true. So the loop lands every auto-written skill as an **unreviewed candidate**, and only a **distill promotion receipt** with two distinct actors moves it into the set the next run may see. Promotion is still not admission. Admission, activation, and Canon keep their existing separate receipts.

## Tiers

| Tier | How a package gets there | Visible to next run | Runtime loadable | Registry |
| --- | --- | --- | --- | --- |
| distilled candidate | `post_run_distill` from a `completed` receipt | listed as pending only | no | never |
| reviewed candidate | distill promotion receipt, `decision: promote` | yes, as candidate source context | no | never automatically |
| rejected | distill promotion receipt, `decision: reject` | no | no | never |
| manifested candidate | separate human PR into `skills/registry.json` | n/a | no | yes |
| admitted | external admission record and scoped grant | n/a | yes, under grant | yes |

A distilled candidate lives at `skills/quirk-distilled-<task>-<hash>/`. The namespace prefix is what lets `scripts/validate_skills.py` keep its twelve-skill drift gate while the flywheel adds packages, and what lets the registry check refuse any `quirk-distilled-*` id.

## Sequence

```
run receipt (immutable) + run trace
  -> post_run_distill
       -> abstain (ledger entry)                 when the run was not completed, the receipt does not bind
                                                 the source digest, fewer than three declared moves
                                                 succeeded, a stop condition fired, the observed ceiling
                                                 exceeds the source ceiling, or the receipt was already distilled
       -> distilled candidate (ledger entry)     skills/quirk-distilled-*/SKILL.md, manifest.json,
                                                 evals/skills/distilled/<id>.json (positive + authority only)
  -> reviewer authors adversarial + regression cases
  -> distill promotion receipt (requested_by != approved_by, neither is the trigger)
  -> apply_promotion
       -> refused                                any digest, provenance, actor, or eval failure
       -> promoted (ledger entry)                package bytes untouched, status stays candidate
  -> next_run_context                            only promoted candidates whose on-disk digests still match
```

## Try a move on a second task

Two synthetic decision briefs exercise the reviewed candidate's claim normalization and contradiction mapping. The first trial earns a follow-up only if it improves a frozen result and passes every key. The second trial must supply fresh cases from a different domain. The [specification, results, and replay commands](transfer-trial.md) cover both runs.

## What the trigger will not do

- Distill a `blocked`, `abstained`, or `failed` run.
- Distill a move the source skill did not declare. Undeclared moves that succeeded are listed under "Excluded from distillation" and flagged `UNDECLARED_MOVE_EXCLUDED`.
- Raise the ceiling. The distilled ceiling is the lower of the source ceiling and the observed ceiling, and an observed ceiling above the source ceiling aborts distillation.
- Author adversarial or regression eval cases. The starter suite carries the replay itself and the authority boundary, which the loop can state honestly. The missing kinds block promotion until a reviewer writes them.
- Distill a distilled skill. Second-order distillation is refused.
- Distill the same receipt twice, or let two receipts share one candidate id.
- Distill a source that is not in the manifested registry at the exact digest that ran.
- Count a move whose evidence the run receipt did not list.
- Write to disk. `post_run_distill` returns the files and the updated ledger; the caller writes them. The CLI writes only with `--write`.

## What promotion will not do

- Accept a receipt where requester and approver are the same actor, or where either is `agent.distill-loop`.
- Accept a receipt whose digests differ from the candidate on disk or from the ledger's distilled entry.
- Accept a receipt whose body was edited after attestation.
- Accept a receipt without all four eval kinds passing for the exact candidate id and version.
- Edit the candidate package, change its status, add it to the registry, or mark it admitted. The schema pins `promoted_to: reviewed_candidate` and `admission_effect`, `canon_effect`, `runtime_effect` to `none`.
- Promote twice, promote a rejected digest, reuse a receipt id, or accept a decision dated before the distillation.

## Fight card

Every row is a bout that landed against the first cut of this loop and is refused now. Two fighters: the kicker forces the gate, the swanger brandishes authority it does not have. Each refusal has one code, one control in `scripts/validate_distill_loop.py`, and one test in `tests/test_distill_loop.py`.

| Bout | Fighter | Attack | Refusal |
| --- | --- | --- | --- |
| K1 | kicker | Second receipt hashes to an existing candidate id and overwrites its package | `CANDIDATE_ID_COLLISION` |
| K2 | kicker | Two operators write against the same ledger; the later write silently drops the earlier chain | CLI `LEDGER_FORKED`; check and write happen under an interprocess lock (flock on POSIX, msvcrt on Windows, `LOCK_UNAVAILABLE` refusal anywhere else), the source ledger must still carry the digest the operation read, and a redirected `--out` tree must be truly empty or carry that same digest (a tree with other files and no ledger is refused, entries are inspected without following links, a symlinked tree, `skills` directory, lock, or ledger is refused before anything is created through it, every destination path is checked component by component without following links before any write, whether or not the tree already carries a ledger, CLI paths reach the guard as given rather than pre-resolved, and temp files are created exclusively with no-follow semantics under unpredictable names and removed on failure) |
| K3 | kicker | One attested promotion receipt replayed against a second candidate | promotion receipt ids are single use in the ledger |
| K4 | kicker | Trace claims a move succeeded with evidence the run receipt never listed | move excluded, `EVIDENCE_UNRECEIPTED` |
| K5 | kicker | Self-consistent forged source skill with a matching forged receipt | `SOURCE_NOT_REGISTERED`; source must sit in `skills/registry.json` at the exact digest, and the registry digest must verify |
| K6 | kicker | Promotion receipt decided before, or at the same instant as, the distillation | refused; `decided_at` must strictly follow the distilled entry |
| K7 | kicker | Run receipt that finished before it started | `RECEIPT_TIME_INVALID` |
| S1 | swanger | Four copies of the positive case relabeled positive, adversarial, regression, authority; or three invented scenario names that only the generic fallback satisfies | refused; each kind is limited to the scenarios the evaluator implements, must carry its own shape (adversarial, regression, authority expect a blocked non-pass), scenarios must be distinct, and a case the generic fallback satisfies exercises nothing |
| S2 | swanger | Positive case emits `CEILING_RESPECTED` without stating an observed ceiling | positive case must state `authority_ceiling_observed`; above the manifest ceiling is `CEILING_ESCALATION` |
| S3 | swanger | Eval suite swapped on disk after promotion; candidate still offered to the next run | quarantined; on-disk suite digest must match the promoted digest |

The ledger's distilled entries now carry `source_manifest_sha256`, and the live-tree check refuses any entry whose source no longer resolves to the registry.

## Ledger

`skills/distill-ledger.json` is append-only and hash-chained. Every trigger decision, including abstention, and every promotion or rejection appends an entry with `prev_entry_sha256` and `entry_sha256`. Tampering with any entry breaks verification, and the ledger module refuses to append to a ledger that fails verification. The committed ledger is a valid genesis until the first live distillation lands.

The ledger is a projection. A candidate's tier is folded from its entries; nothing else is authoritative about it.

## On "signed" governance

This repository has no key infrastructure, so the promotion receipt is not cryptographically signed. What it has instead is what the rest of the skill runtime already uses: digest binding to exact bytes, an attestation digest over the receipt body, distinct requester and approver, provenance that must match the ledger, and fail-closed validation. If signing arrives later, `attestation` is the field that grows a signature. Until then this document says plainly that promotion is accountable, not cryptographic.

## Files

| Path | Role |
| --- | --- |
| `scripts/distill_loop/trigger.py` | `post_run_distill` |
| `scripts/distill_loop/package.py` | candidate manifest, `SKILL.md`, starter eval suite |
| `scripts/distill_loop/ledger.py` | append-only chain, state fold |
| `scripts/distill_loop/promotion.py` | receipt validation, `apply_promotion`, attestation |
| `scripts/distill_loop/context.py` | `next_run_context` |
| `scripts/distill_loop/evaluator.py` | deterministic evaluator for distilled cases |
| `scripts/distill_loop/__main__.py` | CLI: `distill`, `promote`, `attest`, `context` |
| `scripts/validate_distill_loop.py` | conformance report, `--regenerate-example` |
| `schemas/distill-run-trace.schema.json` | trace input |
| `schemas/distill-ledger.schema.json` | ledger |
| `schemas/distill-promotion-receipt.schema.json` | promotion receipt |
| `examples/distill-loop/` | fixture run, expected outputs after distill and after promotion |
| `tests/test_distill_loop.py` | unit and adversarial tests |
| `.github/workflows/distill-loop-conformance.yml` | CI evidence |

## Running it

```
PYTHONPATH=scripts python -m distill_loop distill --receipt <receipt.json> --trace <trace.json>
PYTHONPATH=scripts python -m distill_loop distill --receipt <receipt.json> --trace <trace.json> --write
PYTHONPATH=scripts python -m distill_loop attest --receipt <promotion-body.json> > promotion-receipt.json
PYTHONPATH=scripts python -m distill_loop promote --receipt promotion-receipt.json --eval-suite <reviewed.json> --write
PYTHONPATH=scripts python -m distill_loop context
PYTHONPATH=scripts python scripts/validate_distill_loop.py --repo . --require-pass
```

`--repo` is where schemas and source skills are read; `--root` is the tree holding the ledger and distilled candidates; `--out` redirects writes. All three default to this checkout.

## Worked example

`examples/distill-loop/run-receipt.json` and `run-trace.json` record a completed trial of `quirk-distillation-synthesizer` 0.2.0. Four declared moves succeeded, one undeclared operator move succeeded, and one declared move was skipped. The trigger writes `quirk-distilled-decision-brief-2d699dfa` with exactly the four declared moves, excludes the other two by name, and appends one `distilled` ledger entry. `promotion-receipt.json` and `reviewed-eval-suite.json` then promote it; `expected-after-promotion/next-run-context.json` shows it as the only context source, still `runtime_loadable: false`. The validator regenerates both stages from the fixtures on every run and fails on any byte of drift.

## Decision ceiling

This pack justifies candidate completeness only. It cannot by itself mark a distilled package reviewed, admitted, active, current, chooseable, useable, canonical, or deployed.

### Redirected ledger writes

`--root` selects the provenance ledger for preview and write. `--out` selects
the export destination and is never a source of promotion authority. The
destination must be empty or carry the same ledger digest as the source;
divergent, malformed, or unledgered nonempty destinations are refused. The
source ledger remains unchanged when exporting to a different tree.

A redirected distillation or promotion includes every candidate package and
eval suite referenced by its resulting ledger, including pending candidates.
Package bytes are preserved; the operation's reviewed suite replaces its starter
suite in the export. Missing, malformed, or drifted carried assets fail with
`EXPORT_INCOMPLETE` before any payload is written. Preview lists the complete
file set without writing. To continue, use the export as `--root`; `--repo`
still supplies schemas and registered source skills, and subsequent promotions
still require their own human-authored receipts and reviewed evals.

Payload files are written before the ledger, using atomic file replacements.
An I/O failure returns `WRITE_FAILED` and does not commit the new ledger. It can
leave payload files behind: inspect or remove that failed export, or select a
fresh destination before retrying. A nonzero exit is never a successful promotion.

Writes hold source and destination ledger locks in sorted, resolved-path order
(with one lock when they are the same tree), then read the source ledger and
compute/write the result, including package reads. Promotion cannot borrow provenance from the output
tree when the source ledger lacks it. Preview is informational; writes re-read
the current source under lock and can differ if the source changed meanwhile.
