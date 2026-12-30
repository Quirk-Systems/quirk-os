# When can an obligation count as complete?

A record with a passing status can still lack an identifiable validator. Two
blank snapshots can agree without identifying anything. JSON true and 1
even compare equal in Python. A valid completion now needs nonblank string
IDs on both sides, a named validator, and nonblank evidence and dependency
references. The evaluator preserves exact strings when comparing records.

## Run the comparison

From the repository root with Python 3.11 or later, use two trusted checkouts.
The driver stays fixed. Only the imported grader changes. The historical
checkout is the main revision before this change. No model or service runs.

```sh
git worktree add --detach ../before-completion 80f53905f793751aa47ed4093d5dd035cab608ff
PYTHONPATH=../before-completion/scripts python3 -B scripts/agent_reliability/transitions.py > before.json
# A complete baseline report with mismatches exits 1.
PYTHONPATH=scripts python3 -B scripts/agent_reliability/transitions.py > after.json
PYTHONPATH=scripts python3 - <<'PY'
import json
from pathlib import Path
from agent_reliability.transitions import compare
before, after = (json.loads(Path(p).read_text()) for p in ("before.json", "after.json"))
from hashlib import sha256
for report, root in ((before, Path("../before-completion")), (after, Path("."))):
    actual = sha256((root / "scripts/agent_reliability/pack.py").read_bytes()).hexdigest()
    if report.get("grader_sha256") != actual:
        raise SystemExit("report does not match its checkout")
print(json.dumps(compare(before, after), indent=2))
PY
python3 -B -m unittest discover -s tests -p test_completion_transitions.py -q
```

The comparison rejects missing, malformed or identical grader digests. This
catches importing one implementation twice. Different digests do not establish
that the reports are authentic or correctly ordered. Check both against trusted
checkout bytes as above. For repeatability of a single grader use the audit
or compare the raw reports for equality.

## What counts

The fixed source is C00 in v0.1.2. Each of 11 defect families has three
parameter settings and three snapshots per setting. A valid original must
pass. One deliberately broken assertion must fail. A separately reconstructed
snapshot with a new source revision, fresh assertions and reversed proof
order must pass. This last case catches blanket denial. A separate test
requires every dependent obligation to refresh before completion.
The stages are independent inputs, without persistent provider state.

The baseline accepted 18 of 33 defective inputs. The repair accepted zero.
Both accepted all 66 valid inputs. The other 15 challenges protect existing
behavior on stale revisions, missing proof, duplicates, trajectory failures
and planner sign-off. The pairing key includes the case ID and exact input
digest. Compare the individual regressions even if accuracy is flat. A missing
case, duplicate, changed input, changed label or inconsistent count invalidates
the comparison. The grader audit replays the controls six times, including
reverse order. Those calls check repeatability and do not add observations.

These targeted regression cases were designed after inspecting the grader.
They measure decisions on these controls only. There is no independent test
sample, error-rate estimate, authenticated validator, digest verification
against an external source, live agent run or authority grant. Prior receipts
and fixture bytes stay intact. Revert the code and tests together to reverse
the change. Keep the historical evidence.

Reports and individual rows have closed field sets. Extra or missing fields
invalidate a comparison on either side. Reasons must be a list of strings.
The comparator checks their shape only. It cannot authenticate an explanation.
