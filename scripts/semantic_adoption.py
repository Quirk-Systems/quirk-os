"""Trusted local review CLI. No network, publishing, or admission."""
import argparse
import json
import sys
from pathlib import Path

from sync_control_plane.semantic_adoption import (
    build_authority_trial, inspect_sources, read_from_checkouts,
)

ROOT = Path(__file__).resolve().parents[1]
EVAL = ROOT / "evals/sync-control-plane"
SNAPSHOTS = EVAL / "semantic-source-snapshots"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["inspect", "trial"])
    parser.add_argument("--checkout", action="append", default=[])
    args = parser.parse_args()
    checkouts = {"Quirk-Systems/quirk-os": ROOT}
    for binding in args.checkout:
        repo, sep, path = binding.partition("=")
        if not sep or not repo.startswith("Quirk-Systems/") or not path:
            parser.error("checkout must be Quirk-Systems/repository=/local/path")
        checkouts[repo] = Path(path)
    locks = json.loads((EVAL / "semantic-source-locks.json").read_text())["sources"]
    index = json.loads((SNAPSHOTS / "index.json").read_text())["sources"]
    fixtures = {(r["repository"], r["commit"], r["path"]): r["fixture"] for r in index}
    git_read = read_from_checkouts(checkouts)

    def read(repo, commit, path):
        if repo in checkouts:
            return git_read(repo, commit, path)
        filename = fixtures[(repo, commit, path)]
        if Path(filename).name != filename:
            raise ValueError("unsafe fixture path")
        return (SNAPSHOTS / filename).read_bytes()

    if args.command == "inspect":
        result = inspect_sources(locks, read)
        print(json.dumps(result, indent=2))
        return int(any(r["disposition"] != "observed_not_admitted" for r in result))
    try:
        sys.stdout.buffer.write(build_authority_trial(locks, read) + b"\n")
    except ValueError as exc:
        parser.error(str(exc))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
