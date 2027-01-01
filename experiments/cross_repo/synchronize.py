"""One bounded local refresh: immutable snapshot + locked compare-and-swap pointer."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import uuid
from datetime import datetime, timezone

import compiler
from compiler import canonical, compile_pack, digest, load, pack_receipt, write_pack


def _check_recorded(pack, version):
    """Check an archive from another producer version without re-rendering it.

    The installed compiler cannot reproduce another version's envelopes. The
    snapshot name still covers the exact pack, style and producer receipt.
    """
    source_hash = digest(pack["source"])
    if (not isinstance(version, str) or not version or pack["source_sha256"] != source_hash
            or not pack["projections"]
            or any(item["generator_ref"] != version or item["content_hash"] != source_hash
                   for item in pack["projections"])):
        raise ValueError("snapshot source or projections changed")


def _verify(target, *, legacy_allowed):
    pack = load(target / "pack.json")
    style = load(target / "style-lock.json")
    identity = {"pack": pack, "style_version": digest(style)}
    receipt = load(target / "receipt.json")
    version = receipt["workflow"]
    if version == compiler.VERSION or not legacy_allowed:
        if digest(compile_pack(pack["source"])) != digest(pack):
            raise ValueError("snapshot source or projections changed")
        version = compiler.VERSION
    else:
        _check_recorded(pack, version)
    hashes = receipt["output_sha256"]
    allowed = {"pack.json", "music.json", "arcade.json", "town.json", "index.html", "quirk.css", "style-lock.json"}
    expected = pack_receipt(pack, hashes, version)
    # Existing v1 snapshots had no receipt_hash. Never rewrite them in place.
    if "receipt_hash" in receipt or not legacy_allowed:
        identity["receipt_hash"] = expected["receipt_hash"] = digest(expected)
    if (canonical(receipt) != canonical(expected) or set(hashes) != allowed
            or hashes["quirk.css"] != style["output_sha256"]["quirk.css"]):
        raise ValueError("snapshot receipt does not match")
    for name, expected in hashes.items():
        if hashlib.sha256((target / name).read_bytes()).hexdigest() != expected:
            raise ValueError("snapshot output changed")
    return digest(identity), pack


def _stage(path, value):
    path.write_text(canonical(value) + "\n", encoding="utf-8")
    if load(path) != value:
        raise ValueError("incomplete staged JSON")
    return path


def _history(destination):
    # The bounded stream itself is the index. Never rebuild missing history.
    saved = {}
    successes = {}
    snapshots = destination / "snapshots"
    receipts = destination / "receipts"
    for target in (snapshots.iterdir() if snapshots.exists() else ()):
        if not re.fullmatch("[a-f0-9]{64}", target.name) or target.is_symlink():
            raise ValueError("unexpected snapshot entry")
        snapshot, pack = _verify(target, legacy_allowed=True)
        if snapshot != target.name:
            raise ValueError("snapshot identity changed")
        saved[snapshot] = pack
    for path in (receipts.iterdir() if receipts.exists() else ()):
        if path.suffix != ".json":
            continue
        record = load(path)
        if record["result"] not in ("success", "failed"):
            raise ValueError("unresolved transaction requires inspection")
        if record["result"] == "success":
            snapshot, = record["outputs"]
            if snapshot not in saved or record["inputs"] != [saved[snapshot]["source_sha256"]]:
                raise ValueError("missing or inconsistent snapshot history")
            successes[path.stem] = record
    return saved, successes


def _check_pointer(pointer, successes):
    """Bind the current pointer to the receipt of the transaction that wrote it."""
    if pointer is None:
        if successes:
            raise ValueError("current pointer missing after a recorded success")
        return
    if "transaction" in pointer:
        record = successes.get(pointer["transaction"])
        records = [] if record is None else [record]
    else:
        # Pointers written before transaction IDs: require a receipt for this exact value.
        records = successes.values()
    if not any(canonical(change["after"]) == canonical(pointer)
               for record in records for change in record["changes"]):
        raise ValueError("current pointer has no matching success receipt")


def sync(source, destination, expected_current=None):
    return _publish(destination, expected_current, pack=compile_pack(source))


def restore(snapshot, destination, expected_current):
    """Select archived bytes under the same lease, without reading installed styles."""
    if not isinstance(snapshot, str) or not re.fullmatch("[a-f0-9]{64}", snapshot):
        raise ValueError("invalid snapshot")
    return _publish(destination, expected_current, snapshot=snapshot)


def _publish(destination, expected_current, *, pack=None, snapshot=None):
    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=True)
    lock = destination / ".sync-lock"
    release = True
    lock.mkdir()  # Exclusive local lock. A stale lock requires explicit recovery.
    try:
        pointer = destination / "current.json"
        previous = actual = None
        if pointer.exists():
            previous = load(pointer)
            actual = previous.get("snapshot") if isinstance(previous, dict) else None
            if not isinstance(actual, str) or not re.fullmatch("[a-f0-9]{64}", actual):
                raise ValueError("invalid current snapshot")
        if actual != expected_current:
            raise ValueError("current snapshot changed; reread before retry")
        saved, successes = _history(destination)
        _check_pointer(previous, successes)
        if actual is not None and (actual not in saved or
                                   previous["source_revision"] != saved[actual]["source"]["revision"]):
            raise ValueError("current snapshot does not match history")
        if pack is None:
            if snapshot not in saved:
                raise ValueError("unknown saved snapshot")
            pack = saved[snapshot]
        source = pack["source"]
        revisions = {source["revision"]: pack["source_sha256"]}
        for old in saved.values():
            if old["source"]["id"] != source["id"]:
                raise ValueError("a local stream cannot silently switch source identity")
            revision = old["source"]["revision"]
            if revisions.setdefault(revision, old["source_sha256"]) != old["source_sha256"]:
                raise ValueError("source revision reused for changed meaning")
        if snapshot is None:
            # Render once. Identity covers the actual staged bytes, including
            # HTML and the exact style release captured by the compiler.
            staged = lock / "snapshot"
            write_pack(pack, staged)
            snapshot, written = _verify(staged, legacy_allowed=False)
            if digest(written) != digest(pack):
                raise ValueError("staged snapshot does not match input")
            if snapshot not in saved:
                snapshots = destination / "snapshots"
                snapshots.mkdir(exist_ok=True)
                staged.rename(snapshots / snapshot)
        if actual == snapshot:
            return {"status": "unchanged", "snapshot": snapshot}
        started = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        transaction = uuid.uuid4().hex
        next_pointer = {"snapshot": snapshot, "source_revision": source["revision"], "previous": actual,
                        "transaction": transaction}
        receipt_path = destination / "receipts" / (transaction + ".json")
        receipt_path.parent.mkdir(exist_ok=True)
        receipt = {
            "receiptId": "receipt_sync_" + transaction, "actionId": "action_local_sync",
            "actorId": "local_operator", "target": str(pointer),
            "authority": ["user_authorized_local_reversible_preparation"],
            "inputs": [pack["source_sha256"]], "outputs": [snapshot],
            "startedAt": started, "completedAt": started, "result": "success",
            "changes": [{"path": "current.json", "before": previous, "after": next_pointer}],
            "rollback": {"supported": True, "reference": "Select prior verified snapshot under the same local lock; retain receipts and snapshots"}
            if actual is not None else
            {"supported": False, "reference": "First publication; no prior snapshot exists and no unpublish operation is provided"},
        }
        # Stage both recovery paths before changing current.json. A full disk
        # after publication must not require rewriting either JSON document.
        backup = lock / "previous.json"
        if previous is not None:
            backup.write_bytes(pointer.read_bytes())
            if load(backup) != previous:
                raise ValueError("pointer backup incomplete")
        pending = _stage(lock / "next.json", next_pointer)
        provisional = dict(receipt, result="cancelled", changes=[], outputs=[])
        failure = dict(provisional, result="failed")
        failed = _stage(lock / "failed.json", failure)
        start = _stage(lock / "cancelled.json", provisional)
        # Persist the inspection instruction before publication so it survives
        # even when no further bytes can be written. It lives as long as this lock.
        _stage(lock / "recovery-required.json", {
            "receipt": receipt_path.name, "before": previous, "after": next_pointer,
            "on_interruption": "Hold for explicit pointer and receipt reconciliation",
        })
        release = False
        try:
            os.link(start, receipt_path)  # Atomic create only. Preserve older receipts.
        except OSError:
            release = True
            raise
        try:
            os.replace(pending, pointer)
            if load(pointer) != next_pointer:
                raise ValueError("pointer postcondition failed")
            receipt["completedAt"] = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
            success = _stage(lock / "success.json", receipt)
            os.replace(success, receipt_path)
        except BaseException:
            # An interrupt may follow a successful rename. Never undo a committed
            # receipt or overwrite unrecognized state. Leave the lock for inspection.
            if load(receipt_path) != provisional:
                raise
            current = load(pointer) if pointer.exists() else None
            if current == next_pointer:
                if previous is None:
                    pointer.unlink()
                else:
                    os.replace(backup, pointer)
            if pointer.exists() != (previous is not None) or (previous is not None and load(pointer) != previous):
                raise RuntimeError("pointer recovery incomplete")
            os.replace(failed, receipt_path)
            if load(receipt_path) != failure:
                raise RuntimeError("failure receipt recovery incomplete")
            release = True
            raise
        if load(receipt_path) != receipt:
            raise RuntimeError("success receipt publication incomplete")
        release = True
        return {"status": "updated", "snapshot": snapshot, "receipt": str(receipt_path)}
    finally:
        if release:
            shutil.rmtree(lock)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("source", help="source file, or saved snapshot digest with --restore")
    parser.add_argument("--restore", action="store_true")
    parser.add_argument("destination", type=Path)
    parser.add_argument("--expected-current")
    args = parser.parse_args()
    if args.restore:
        result = restore(args.source, args.destination, args.expected_current)
    else:
        result = sync(load(args.source), args.destination, args.expected_current)
    print(json.dumps(result, sort_keys=True))
