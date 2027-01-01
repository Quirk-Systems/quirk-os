# Does a reviewed move help on the next brief?

The Distill Loop can offer a reviewed candidate to the next run. A maintainer still needs to know what another task gains by using it. This trial takes two moves from the reviewed decision-brief fixture, applies them to two new synthetic domains, and compares the resulting briefs with a fixed baseline. The operator gets a repeatable local comparison before proposing a wider trial. [Distill Loop at the source revision](https://github.com/Quirk-Systems/quirk-os/blob/80f53905f793751aa47ed4093d5dd035cab608ff/docs/distill-loop/README.md)

## Brief and design

A brief that says only “Tuesday” hides an important decision when a second supplier record says “Thursday.” Agreement matters too. When two records say “Thursday,” a reviewer may need both sources. A brief should preserve every distinct value and every source for the same subject and attribute, while keeping different attributes separate.

| Trial element | Specification |
| --- | --- |
| Input | One reviewed candidate, its ledger and package, and a versioned file of source-tagged claims and expected answers. Both arms receive the same ordered claims. |
| Baseline | Emit the first claim for each exact key, with that claim’s source ID. This deliberately simple comparator has no status as an existing production practice. |
| Candidate | A local reference implementation of `normalize_claims` and `map_contradictions` groups claims by exact key, retains each distinct value and each supporting source ID, and orders them consistently. |
| Measure | For each key, compare its agreement or conflict state, complete value set and source-ID set with the frozen answer. A gain is a key that only the candidate answers correctly. A regression is a key that only the baseline answers correctly. |
| Decision rule | Any incorrect candidate key yields `revise`, including a key both arms miss. When both arms pass every key, the result is `no_gain`. Passing every key with at least one gain in the seed yields `repeat_on_new_source`. Repeating that result on the linked follow-up yields `seek_independent_trial`, the stop for this two-round exercise. |

A key marked `agreed` has one distinct value. Its source list distinguishes a single report from corroboration.

The first round uses supplier handoffs. The second uses exhibit schedules. Each domain has a disagreement, independent attributes, and two sources that agree. For `crate-17.delivery_day`, preserving both Tuesday and Thursday keeps the conflict visible. For `show-8.doors_at` and `show-8.talk_at`, both arms should preserve two separate answers. [Commit freezing both fixtures](https://github.com/Quirk-Systems/quirk-os/commit/2909a6d53fa5c41e1a040aa3550eb90597c1d199) · [Supplier cases](../../examples/distill-loop/transfer-seed.json) · [Exhibit cases](../../examples/distill-loop/transfer-trial.json)

The runner resolves the candidate through `next_run_context`, verifies its manifest, and binds the previous round in `previous_trial`. The comparator builds both answers from claims before scoring them. Its Python implementation fixes the meaning of the two moves for this experiment. [Runner](../../scripts/distill_loop/transfer_run.py) · [Comparator](../../scripts/distill_loop/transfer.py)

## From specification to implementation

The CLI verifies the selected candidate against its ledger, manifest, skill text and reviewed evaluation suite. The comparison groups claims and scores both outputs against the supplied answer key. The follow-up binds the earlier receipt by digest. For a question about a Git revision, input preparation records each included or excluded source before scoring. The candidate text stays reference material throughout. [CLI and receipt construction](../../scripts/distill_loop/transfer_run.py) · [Comparison](../../scripts/distill_loop/transfer.py) · [Revision selection](../../scripts/distill_loop/revision_scope.py)

## Run the worked example

From the repository root in a POSIX shell, install the evaluation dependencies in your project’s Python environment. `distill` and `promote` reconstruct the reviewed candidate from synthetic receipts in a disposable directory. `transfer-trial` replays the seed, checks whether its result calls for a new source, and prints the linked follow-up comparison as JSON.

```sh
set -eu
python -m pip install -r requirements-evals.txt
trial_root=$(mktemp -d)
export PYTHONPATH=scripts

python -m distill_loop distill --root "$trial_root" --write \
  --receipt examples/distill-loop/run-receipt.json \
  --trace examples/distill-loop/run-trace.json
python -m distill_loop promote --root "$trial_root" --write \
  --receipt examples/distill-loop/promotion-receipt.json \
  --eval-suite examples/distill-loop/reviewed-eval-suite.json
python -m distill_loop transfer-trial --root "$trial_root" \
  --candidate quirk-distilled-decision-brief-2d699dfa \
  --after examples/distill-loop/transfer-seed.json \
  --trial examples/distill-loop/transfer-trial.json
```

Run `PYTHONPATH=scripts python scripts/validate_distill_loop.py --repo . --require-pass` to check the repository fixtures. To inspect the seed on its own, omit `--after` and pass the seed file as `--trial`. The linked form binds the recomputed seed receipt to the follow-up and refuses reused domains, case IDs or claim key/value pairs, even when the same claims are redistributed among cases. A reviewer must still judge whether paraphrased cases test a genuinely new situation. If the trial exits nonzero, inspect the diagnostic before using the output. Restart with a fresh temporary directory, or replay just the final command against the same reviewed state.

## Read the result

| Round (three cases each) | Exact keys, baseline | Exact keys, candidate | Gains / regressions | Sources cited, baseline → candidate |
| --- | ---: | ---: | ---: | ---: |
| Supplier seed | 3 of 5 | 5 of 5 | 2 / 0 | 5 → 7 |
| Exhibit follow-up | 2 of 4 | 4 of 4 | 2 / 0 | 4 → 6 |

In each round, one gain preserves a disagreement and the other preserves a second source for a value already present. The answer groups sources by key. To see which source supplied a particular time, inspect its original claim in the fixture. Human review time, adoption, live decision quality and maintenance cost remain unmeasured. The receipt records a recommendation and confers no authority to run the candidate or publish a change. [Retained follow-up receipt](../../examples/distill-loop/transfer-receipt.json)

## A superseded source in Project Scaffold

Which Node versions did `package.json` allow at commit `22496c81c8b96921b52296ca735da6f0f92d9f12`? In PR #149, line 106 changed from `>=20.0.0` in the parent to `^22.22.2 || ^24.15.0` at the requested revision. The frozen packet contains both declarations, the target first, and one expected answer. [PR #149](https://github.com/Quirk-Systems/project-scaffold/pull/149) · [Target declaration](https://github.com/Quirk-Systems/project-scaffold/blob/22496c81c8b96921b52296ca735da6f0f92d9f12/package.json#L106) · [Parent declaration](https://github.com/Quirk-Systems/project-scaffold/blob/1e04dfc91941905fff7312403bf0817eb2768c0f/package.json#L106)

| Stage | Input that both arms see | Exact keys, baseline / candidate | Decision |
| --- | --- | ---: | --- |
| Before repair | Target and parent, each with its original source | 1 of 1 / 0 of 1 | `revise`. The candidate reports a conflict between historical revisions. |
| After repair | Only the claim matching the requested full commit SHA | 1 of 1 / 1 of 1 | `no_gain`. Both recover the target range and its source. |

The fixture records transcribed values and immutable source lines. The runner checks the supplied metadata offline. A reviewer can verify each value at its linked line. The repair applies revision scope during input preparation for both arms. The candidate’s two moves, original packet, question and expected answer stay fixed. The input order favors the first-claim baseline before repair. The paired outcome supports filtering by requested revision and supplies no evidence of a candidate advantage on this task. From the same temporary root, run both stages. Inspect `before` with `provenance.before`, then `after` with `provenance.after`. Each pair identifies its comparison receipt and the source links it included or excluded. [Frozen probe](../../examples/distill-loop/transfer-revision-probe.json) · [Retained before/after receipt](../../examples/distill-loop/transfer-revision-receipt.json)

```sh
python -m distill_loop revision-trial --root "$trial_root" \
  --candidate quirk-distilled-decision-brief-2d699dfa \
  --trial examples/distill-loop/transfer-revision-probe.json
```

## Run the next iteration

1. **Freeze a new decision before collecting outputs.** An independent receiving team selects a pending brief it actually needs, records its existing process, and seals the sources, revision scope and acceptance criteria. Name the person who will accept or return the brief. Preserve this trial’s files and record the candidate revision so both runs can be replayed.
2. **Measure practical cost.** Give the baseline and candidate the same independent sources. Have a reviewer score omitted conflicts and source attributions with the frozen criteria. Record preparation, reading and correction minutes for both arms. Leave missing observations unknown. A previous Quirk handoff recovered a requirement while increasing input and output size, and its human time remained unknown. [Prior paired handoff](https://github.com/Quirk-Systems/quirk-skills/blob/c04ba34cd3910351912001e519d89d4d5c4555fa/candidate/runtime-evidence-lesson/trials/02-feed/results.md)
3. **Decide what to carry.** Keep the reference optional while it earns a repeatable improvement on fresh work. If a clean case regresses or extra review cost erases the gain, retain the receipts, revert to the prior procedure, and revise one move for a new comparison. Record who made that decision, what changed, and the next task that could overturn it. Wider adoption belongs to the receiving team.
