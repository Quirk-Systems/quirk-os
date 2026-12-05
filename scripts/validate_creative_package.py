"""Candidate package integrity check. Does not parse, execute or authorize media."""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import stat

from jsonschema import Draft202012Validator

SCHEMA = Path(__file__).resolve().parents[1] / "schemas/creative-package.candidate.schema.json"
MAX_MANIFEST = 2 * 1024 * 1024


def strict_json(raw):
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError(f"duplicate JSON key: {key}")
            result[key] = value
        return result
    return json.loads(raw, object_pairs_hook=pairs,
                      parse_constant=lambda x: (_ for _ in ()).throw(ValueError(x)))


def safe_file(root, name):
    parts = name.split("/")
    if (not re.fullmatch(r"[A-Za-z0-9._/-]+", name) or
            any(p in {"", ".", ".."} for p in parts) or
            PurePosixPath(name).is_absolute()):
        raise ValueError(f"unsafe relative path: {name}")
    path = root
    for part in parts:
        path = path / part
        if path.is_symlink():
            raise ValueError(f"symlink rejected: {name}")
    if not stat.S_ISREG(path.stat().st_mode):
        raise ValueError(f"not a regular file: {name}")
    return path


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return "sha256:" + h.hexdigest()


def inspect_package(directory):
    errors, holds, losses = [], [], []
    manifest_digest = None
    try:
        root = Path(directory).resolve(strict=True)
        path = safe_file(root, "manifest.json")
        with path.open("rb") as stream:
            raw = stream.read(MAX_MANIFEST + 1)
        if len(raw) > MAX_MANIFEST:
            raise ValueError("manifest too large")
        manifest_digest = "sha256:" + hashlib.sha256(raw).hexdigest()
        data = strict_json(raw.decode("utf-8"))
        schema = strict_json(SCHEMA.read_text(encoding="utf-8"))
        Draft202012Validator.check_schema(schema)
        errors.extend(sorted(f"{e.json_path}: {e.message}" for e in
                             Draft202012Validator(schema).iter_errors(data)))
        if not errors:
            files = {}
            for item in data["files"]:
                name = item["path"]
                if name == "manifest.json" or name.casefold() in files:
                    errors.append(f"duplicate or reserved path: {name}")
                    continue
                files[name.casefold()] = item
                try:
                    if digest(safe_file(root, name)) != item["digest"]:
                        errors.append(f"digest mismatch: {name}")
                except (OSError, ValueError) as exc:
                    errors.append(str(exc))
            if not any(f["role"] == "source" for f in files.values()):
                errors.append("native source inventory required")
            if data["rights"]["status"] != "clear" or not data["rights"]["provenance_refs"]:
                holds.append("rights clearance or provenance unresolved")
            choices = [p["id"] for p in data["protected_choices"]]
            if len(set(choices)) != len(choices):
                errors.append("duplicate protected choice ID")
            ids = set()
            for target in data["targets"]:
                tid = target["id"]
                if tid in ids:
                    errors.append(f"duplicate target ID: {tid}")
                ids.add(tid)
                name = target["artifact_path"]
                entry = files.get(name.casefold())
                if not entry or entry["path"] != name or entry["role"] not in {"runtime", "composition"}:
                    errors.append(f"target {tid}: undeclared runtime/composition artifact")
                if target["format"] not in {"native", "other"} and not name.endswith("." + target["format"]):
                    errors.append(f"target {tid}: format/extension mismatch")
                if set(target["choices"]) != set(choices):
                    errors.append(f"target {tid}: incomplete protected-choice inventory")
                for kind in ("dimensions", "choices"):
                    for key, item in sorted(target[kind].items()):
                        status = item["status"]
                        if status != "preserved":
                            losses.append({"target": tid, "kind": kind, "id": key, **item})
                        if status == "unverified" or (kind == "choices" and status != "preserved"):
                            holds.append(f"{tid}/{kind}/{key}: {status}")
                        if status == "preserved" and not item.get("evidence_ref"):
                            holds.append(f"{tid}/{kind}/{key}: preservation evidence missing")
    except (OSError, ValueError, RecursionError) as exc:
        errors.append(str(exc))
    return {"manifest_digest": manifest_digest,
            "structural_status": "invalid" if errors else "valid",
            "review_disposition": "HOLD" if errors or holds else "REVIEW_REQUIRED",
            "errors": errors, "holds": holds, "declared_losses": losses,
            "semantic_verification": "not_run", "rights_verification": "not_run",
            "authority_effect": "none"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory")
    result = inspect_package(parser.parse_args().directory)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 1 if result["review_disposition"] == "HOLD" else 0


if __name__ == "__main__":
    raise SystemExit(main())
