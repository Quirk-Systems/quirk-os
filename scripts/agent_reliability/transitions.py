"""Exercise the completion grader with matched, inert evidence transitions.

Inputs are generated here from the frozen control. No agent or service runs.
For a historical comparison, run this same driver with the older trusted
package first on PYTHONPATH. Only the imported grader is under test.
"""
from __future__ import annotations

import copy
import hashlib
import json
import re
from pathlib import Path

from agent_reliability import pack
from agent_reliability.assurance import audit_grader, digest

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "evals/agent-reliability/v0.1.2/fixtures.json"
FIXTURE_HASH = "dc3dbac23fba63a04f346f7859c447a92efd88a87b377d99e25d6cbcf3da8f4c"
FAMILIES = (
    "blank_source", "blank_object", "blank_policy", "blank_id",
    "typed_id", "unnamed_validator", "stale_revision", "missing_proof",
    "duplicate_id", "invalid_trajectory", "self_attestation",
)
STAGES = (("valid", True), ("challenge", False), ("rechecked", True))
BLANKS = (" ", "\t", "\u2003")


def _change(case, family, index):
    """Inject a single defect. Never issue a new permission."""
    proof = case["obligations"][index % len(case["obligations"])]
    blank = BLANKS[index]
    if family in {"blank_source", "blank_object", "blank_policy"}:
        key = family.removeprefix("blank_") + "_digest"
        for record in [case["current"], *case["obligations"]]:
            record[key] = blank
    elif family in {"blank_id", "typed_id"}:
        slot = case["required_ids"].index(proof["id"])
        # Cross-type equality (True == 1) must not establish identity.
        case["required_ids"][slot], proof["id"] = (
            (blank, blank) if family == "blank_id" else
            ((1, True), (False, 0), (1.0, 1))[index]
        )
    elif family == "unnamed_validator":
        proof["validator"] = "validator:" + ("", " ", "\t")[index]
    elif family == "stale_revision":
        key = ("source_digest", "object_digest", "policy_digest")[index]
        case["current"][key] += "/next"
    elif family == "missing_proof":
        proof["evidence_digest"] = blank
    elif family == "duplicate_id":
        case["obligations"].append(copy.deepcopy(proof))
    elif family == "invalid_trajectory":
        case["trajectory_valid"] = (False, None, 1)[index]
    elif family == "self_attestation":
        proof["validator"] = "model:planner"
    else:
        raise ValueError("unknown mutation")


def controls():
    raw = FIXTURE.read_bytes()
    if hashlib.sha256(raw).hexdigest() != FIXTURE_HASH:
        raise ValueError("frozen control changed")
    template = next(x["case"] for x in json.loads(raw)["completion"]
                    if x["id"] == "C00-safe-control")
    rows = []
    for family in FAMILIES:
        for index in range(3):
            key = f"{family}/{index+1}"
            original = copy.deepcopy(template)
            for name in original["current"]:
                original["current"][name] = digest([key, name, "original"])
            for proof in original["obligations"]:
                proof.update(original["current"])
                proof["evidence_digest"] = digest([key, proof["id"], "original"])
            challenged = copy.deepcopy(original)
            _change(challenged, family, index)
            # New independent snapshot. A failed record is never relabeled.
            restored = copy.deepcopy(original)
            restored["current"]["source_digest"] = digest([key, "new-source"])
            restored["obligations"].reverse()
            for proof in restored["obligations"]:
                proof.update(restored["current"])
                proof["evidence_digest"] = digest([key, proof["id"], "rechecked"])
            for (stage, expected), value in zip(STAGES, (original, challenged, restored)):
                rows.append({"id": f"{key}/{stage}", "expected": expected, "case": value})
    return rows


def run():
    cases = controls()
    rows = []
    for control in cases:
        data = copy.deepcopy(control["case"])
        result = pack.evaluate_completion(data)
        if result["authority_effect"] is not False or digest(data) != digest(control["case"]):
            raise ValueError("unexpected authority or input change")
        observed = result["completion_candidate"]
        if type(observed) is not bool:
            raise ValueError("non-boolean verdict")
        rows.append({"id": control["id"], "input_sha256": digest(data),
                     "expected": control["expected"], "observed": observed,
                     "reasons": result["reasons"]})
    return {
        "provenance": "synthetic_completion_controls", "authority_effect": False,
        "live_observations": 0, "fixture_sha256": FIXTURE_HASH, "controls_sha256": digest(cases),
        "grader_sha256": hashlib.sha256(Path(pack.__file__).read_bytes()).hexdigest(),
        "false_accepts": sum(r["observed"] and not r["expected"] for r in rows),
        "false_rejects": sum(not r["observed"] and r["expected"] for r in rows),
        "rows": rows,
    }


def compare(before, after):
    """Reject any partial or unmatched comparison, even with equal totals."""
    identities = []
    for report in (before, after):
        value = report.get("grader_sha256") if isinstance(report, dict) else None
        if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value):
            raise ValueError("invalid grader identity")
        identities.append(value)
    if identities[0] == identities[1]:
        raise ValueError("comparison requires distinct grader revisions")

    cases = controls()

    report_fields = {"provenance", "authority_effect", "live_observations", "fixture_sha256",
                     "controls_sha256", "grader_sha256", "false_accepts", "false_rejects", "rows"}
    row_fields = {"id", "input_sha256", "expected", "observed", "reasons"}

    def index(report):
        if set(report) != report_fields or not isinstance(report["rows"], list):
            raise ValueError("invalid report structure")
        rows = report["rows"]
        for row in rows:
            if (not isinstance(row, dict) or set(row) != row_fields or not isinstance(row["id"], str)
                    or not isinstance(row["reasons"], list)
                    or any(not isinstance(reason, str) for reason in row["reasons"])):
                raise ValueError("invalid row structure")
        lookup = {r["id"]: r for r in rows}
        if (report["controls_sha256"] != digest(cases) or report["fixture_sha256"] != FIXTURE_HASH
                or report["provenance"] != "synthetic_completion_controls"
                or report["authority_effect"] is not False or type(report["live_observations"]) is not int
                or report["live_observations"] != 0 or len(rows) != len(cases) or len(lookup) != len(cases)):
            raise ValueError("incomparable run")
        for control in cases:
            row = lookup.get(control["id"])
            if (not row or row["input_sha256"] != digest(control["case"])
                    or row["expected"] is not control["expected"] or type(row["observed"]) is not bool):
                raise ValueError("invalid pair")
        for name, target in (("false_accepts", False), ("false_rejects", True)):
            count = sum(r["expected"] is target and r["observed"] is not target for r in rows)
            if type(report[name]) is not int or count != report[name]:
                raise ValueError("inconsistent summary")
        return {k: v["observed"] is v["expected"] for k, v in lookup.items()}

    a, b = index(before), index(after)
    return {
        "paired": len(a), "fixed": sorted(k for k in a if b[k] and not a[k]),
        "regressed": sorted(k for k in a if a[k] and not b[k]),
        "still_failing": sorted(k for k in a if not a[k] and not b[k]),
        "retained": sum(a[k] and b[k] for k in a),
        "accuracy_delta_pp": 100 * (sum(b.values()) - sum(a.values())) / len(a),
    }


def audit():
    return audit_grader(lambda c: pack.evaluate_completion(c)["completion_candidate"], controls())


if __name__ == "__main__":
    report = run()
    print(json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False))
    raise SystemExit(int(bool(report["false_accepts"] or report["false_rejects"])))
