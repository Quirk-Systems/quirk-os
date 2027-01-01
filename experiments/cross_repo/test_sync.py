import copy
import hashlib
import os
import shutil
from contextlib import contextmanager
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import synchronize
from compiler import canonical, digest, load
from synchronize import sync

SOURCE = load(Path(__file__).with_name("source.json"))


@contextmanager
def release(root):
    # Both the compiler and synchronizer must see the same real release.
    styles = root / "styles"
    shutil.copytree(Path(__file__).with_name("styles"), styles)
    css = styles / "quirk.css"
    css.write_bytes(css.read_bytes() + b"\n/* second release */\n")
    lock = load(styles / "style-lock.json")
    lock["output_sha256"]["quirk.css"] = hashlib.sha256(css.read_bytes()).hexdigest()
    (styles / "style-lock.json").write_text(canonical(lock))
    with patch("compiler.__file__", str(root / "compiler.py")), \
            patch("synchronize.__file__", str(root / "synchronize.py")):
        yield


class LocalSyncTests(unittest.TestCase):
    def test_refresh_replay_and_revision_history(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            first = sync(SOURCE, root)
            self.assertEqual(first["status"], "updated")
            self.assertEqual(sync(SOURCE, root, first["snapshot"])["status"], "unchanged")
            self.assertEqual(len(list((root / "receipts").glob("*.json"))), 1)
            updated = copy.deepcopy(SOURCE)
            updated["revision"] = "0.2.0"
            updated["branches"]["town"] = "A different fictional consequence."
            with self.assertRaises(ValueError):
                sync(updated, root, None)
            second = sync(updated, root, first["snapshot"])
            self.assertEqual(load(root / "current.json")["previous"], first["snapshot"])
            self.assertNotEqual(second["snapshot"], first["snapshot"])
            self.assertEqual(load(root / "snapshots" / first["snapshot"] / "pack.json")["source"], SOURCE)
            restored = sync(SOURCE, root, second["snapshot"])
            self.assertEqual(restored["snapshot"], first["snapshot"])
            self.assertEqual(load(root / "current.json")["snapshot"], first["snapshot"])

    def test_lock_and_tamper_block_delivery(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            first = sync(SOURCE, root)
            lock = root / ".sync-lock"
            lock.mkdir()
            with self.assertRaises(FileExistsError):
                sync(SOURCE, root, first["snapshot"])
            lock.rmdir()
            (root / "snapshots" / first["snapshot"] / "town.json").write_text("{}")
            with self.assertRaises(ValueError):
                sync(SOURCE, root, first["snapshot"])

    def test_pointer_failure_keeps_prior_and_marks_receipt_failed(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            replace = os.replace

            def fail_pointer(src, dst):
                if dst == root / "current.json":
                    raise OSError("simulated pointer failure")
                return replace(src, dst)

            with patch("synchronize.os.replace", side_effect=fail_pointer):
                with self.assertRaises(OSError):
                    sync(SOURCE, root)
            self.assertFalse((root / "current.json").exists())
            self.assertFalse((root / ".sync-lock").exists())
            receipt = load(next((root / "receipts").glob("*.json")))
            self.assertEqual(receipt["result"], "failed")
            self.assertEqual(receipt["changes"], [])

    def test_source_version_cannot_hide_meaning_change(self):
        with tempfile.TemporaryDirectory() as temp:
            first = sync(SOURCE, temp)
            changed = copy.deepcopy(SOURCE)
            changed["words"] = "Different meaning under the same revision."
            with self.assertRaisesRegex(ValueError, "revision reused"):
                sync(changed, temp, first["snapshot"])

    def test_style_release_is_part_of_snapshot_identity(self):
        with tempfile.TemporaryDirectory() as temp:
            first = sync(SOURCE, temp)
            with release(Path(temp)):
                second = sync(SOURCE, temp, first["snapshot"])
            self.assertNotEqual(first["snapshot"], second["snapshot"])

    def test_receipt_does_not_claim_success_before_pointer_delivery(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            original_replace = os.replace
            def inspect_provisional(before, after):
                receipt = load(next((root / "receipts").glob("*.json")))
                self.assertEqual(receipt["result"], "cancelled")
                self.assertEqual(receipt["changes"], [])
                return original_replace(before, after)
            with patch("synchronize.os.replace", side_effect=inspect_provisional):
                sync(SOURCE, root)
            self.assertEqual(load(next((root / "receipts").glob("*.json")))["result"], "success")

    def test_rollback_is_claimed_only_with_a_prior_snapshot(self):
        with tempfile.TemporaryDirectory() as temp:
            first = sync(SOURCE, temp)
            self.assertFalse(load(first["receipt"])["rollback"]["supported"])
            second = sync(dict(SOURCE, revision="0.2.0"), temp, first["snapshot"])
            self.assertTrue(load(second["receipt"])["rollback"]["supported"])

    def test_missing_pointer_or_receipt_is_detected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            first = sync(SOURCE, root)
            pointer = root / "current.json"
            saved = pointer.read_bytes()
            pointer.unlink()
            with self.assertRaisesRegex(ValueError, "pointer missing"):
                sync(SOURCE, root)
            self.assertFalse(pointer.exists())
            pointer.write_bytes(saved)
            receipt = Path(first["receipt"])
            receipt.rename(root / "moved.json")
            for action in (lambda: sync(SOURCE, root, first["snapshot"]),
                           lambda: synchronize.restore(first["snapshot"], root, first["snapshot"])):
                with self.assertRaisesRegex(ValueError, "no matching success receipt"):
                    action()
            (root / "moved.json").rename(receipt)
            self.assertEqual(sync(SOURCE, root, first["snapshot"])["status"], "unchanged")

    def test_pointer_is_bound_to_its_own_transaction(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            first = sync(SOURCE, root)
            second = sync(dict(SOURCE, revision="0.2.0"), root, first["snapshot"])
            pointer = load(root / "current.json")
            pointer["transaction"] = Path(first["receipt"]).stem
            (root / "current.json").write_text(canonical(pointer))
            with self.assertRaisesRegex(ValueError, "no matching success receipt"):
                sync(SOURCE, root, second["snapshot"])

    def test_pointer_without_transaction_id_uses_its_recorded_value(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            first = sync(SOURCE, root)
            pointer = load(root / "current.json")
            del pointer["transaction"]
            (root / "current.json").write_text(canonical(pointer))
            receipt = load(first["receipt"])
            receipt["changes"][0]["after"] = pointer
            Path(first["receipt"]).write_text(canonical(receipt))
            self.assertEqual(sync(SOURCE, root, first["snapshot"])["status"], "unchanged")
            receipt["changes"][0]["after"] = dict(pointer, previous="0" * 64)
            Path(first["receipt"]).write_text(canonical(receipt))
            with self.assertRaisesRegex(ValueError, "no matching success receipt"):
                sync(SOURCE, root, first["snapshot"])

    def test_failed_first_run_can_be_retried(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "stream"
            replace = os.replace

            def fail_pointer(src, dst):
                if dst == root / "current.json":
                    raise OSError("simulated pointer failure")
                return replace(src, dst)

            with patch("synchronize.os.replace", side_effect=fail_pointer):
                with self.assertRaises(OSError):
                    sync(SOURCE, root)
            self.assertEqual(sync(SOURCE, root)["status"], "updated")

    def test_archives_from_an_older_producer_stay_usable(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            first = sync(SOURCE, root)["snapshot"]
            newer = "cross-repo-fixture/0.2"
            with patch("compiler.VERSION", newer):
                second = sync(dict(SOURCE, fixture_version=newer, revision="0.2.0"), root, first)["snapshot"]
                self.assertEqual(synchronize.restore(first, root, second)["status"], "updated")
                pack = root / "snapshots" / first / "pack.json"
                changed = load(pack)
                changed["projections"][0]["projection"]["words"] = "Replaced"
                pack.write_text(canonical(changed))
                receipt = load(pack.with_name("receipt.json"))
                receipt.pop("receipt_hash")
                receipt["output_sha256"]["pack.json"] = hashlib.sha256(pack.read_bytes()).hexdigest()
                receipt["receipt_hash"] = digest(receipt)
                pack.with_name("receipt.json").write_text(canonical(receipt))
                with self.assertRaisesRegex(ValueError, "snapshot identity"):
                    synchronize.restore(second, root, first)


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.pointer = self.root / "current.json"
        self.lock = self.root / ".sync-lock"
        self.first = sync(SOURCE, self.root)["snapshot"]
        self.original = self.pointer.read_bytes()
        self.prior = next((self.root / "receipts").glob("*.json"))
        self.prior_bytes = self.prior.read_bytes()
        self.new = dict(SOURCE, revision="0.2.0", words="Return the favor.")

    def tearDown(self):
        self.assertEqual(self.prior.read_bytes(), self.prior_bytes)

    def latest(self):
        path, = set((self.root / "receipts").glob("*.json")) - {self.prior}
        result = load(path)
        self.assertEqual(result["changes"], [])
        self.assertEqual(result["outputs"], [])
        return result["result"]

    def test_revision_cannot_be_redefined_after_advance_or_rollback(self):
        second = sync(self.new, self.root, self.first)["snapshot"]
        with self.assertRaisesRegex(ValueError, "revision reused"):
            sync(dict(SOURCE, words="Replacement"), self.root, second)
        self.assertEqual(load(self.pointer)["snapshot"], second)
        self.assertEqual(sync(SOURCE, self.root, second)["snapshot"], self.first)
        with self.assertRaisesRegex(ValueError, "revision reused"):
            sync(dict(self.new, attribution="Replacement"), self.root, self.first)
        self.assertEqual(len(list((self.root / "snapshots").iterdir())), 2)
        self.assertEqual(len(list((self.root / "receipts").iterdir())), 3)

    def test_json_boolean_is_not_a_number(self):
        changed = copy.deepcopy(SOURCE)
        changed["extensions"]["unknown_future_field"]["preserve"] = 1
        with self.assertRaisesRegex(ValueError, "revision reused"):
            sync(changed, self.root, self.first)
        self.assertEqual(self.pointer.read_bytes(), self.original)

    def test_changed_renderer_and_single_style_capture(self):
        import compiler
        escape = compiler.html.escape
        reads = []

        def observe(path):
            if Path(path).name == "style-lock.json":
                reads.append(path)
            return load(path)

        with patch("compiler.load", side_effect=observe), \
                patch("compiler.html.escape", side_effect=lambda text: escape(text) + " "):
            second = sync(SOURCE, self.root, self.first)["snapshot"]
        self.assertEqual(len(reads), 1)
        self.assertNotEqual(second, self.first)
        self.assertEqual(sync(SOURCE, self.root, second)["snapshot"], self.first)

    def test_receipt_is_bound_to_snapshot_identity(self):
        old = self.root / "snapshots" / self.first
        receipt = load(old / "receipt.json")
        claimed = receipt.pop("receipt_hash")
        self.assertEqual(claimed, digest(receipt))
        (old / "index.html").write_bytes(b"replaced")
        receipt["output_sha256"]["index.html"] = hashlib.sha256(b"replaced").hexdigest()
        receipt["receipt_hash"] = digest(receipt)
        (old / "receipt.json").write_text(canonical(receipt))
        with self.assertRaisesRegex(ValueError, "snapshot identity"):
            synchronize.restore(self.first, self.root, self.first)

    def test_missing_saved_revision_blocks_reassignment(self):
        second = sync(self.new, self.root, self.first)["snapshot"]
        shutil.rmtree(self.root / "snapshots" / self.first)
        with self.assertRaises(ValueError):
            sync(dict(SOURCE, words="Replacement"), self.root, second)
        self.assertEqual(load(self.pointer)["snapshot"], second)

    def test_exact_restore_without_installed_styles(self):
        old = self.root / "snapshots" / self.first
        before = {p.name: p.read_bytes() for p in old.iterdir()}
        with release(self.root):
            second = sync(SOURCE, self.root, self.first)["snapshot"]
            self.assertNotEqual(before["quirk.css"], (old.parent / second / "quirk.css").read_bytes())
            shutil.rmtree(self.root / "styles")
            with self.assertRaisesRegex(ValueError, "current snapshot changed"):
                synchronize.restore(self.first, self.root, self.first)
            self.lock.mkdir()
            with self.assertRaises(FileExistsError):
                synchronize.restore(self.first, self.root, second)
            self.lock.rmdir()
            result = synchronize.restore(self.first, self.root, second)
            self.assertEqual(result["snapshot"], self.first)
            self.assertEqual(load(self.pointer)["previous"], second)
            self.assertEqual(load(result["receipt"])["outputs"], [self.first])
            self.assertEqual(synchronize.restore(self.first, self.root, self.first)["status"], "unchanged")
        self.assertEqual(before, {p.name: p.read_bytes() for p in old.iterdir()})
        self.assertEqual(len(list((self.root / "receipts").iterdir())), 3)

    def test_restore_rejects_forged_style_identity_and_unknown_target(self):
        second = sync(self.new, self.root, self.first)["snapshot"]
        for target in ("../current.json", "0" * 64, None):
            with self.assertRaises(ValueError):
                synchronize.restore(target, self.root, second)
        old = self.root / "snapshots" / self.first
        style = old / "style-lock.json"
        style.write_text(canonical(dict(load(style), source="replaced")))
        receipt = load(old / "receipt.json")
        receipt["output_sha256"][style.name] = hashlib.sha256(style.read_bytes()).hexdigest()
        (old / "receipt.json").write_text(canonical(receipt))
        with self.assertRaises(ValueError):
            synchronize.restore(self.first, self.root, second)
        self.assertEqual(load(self.pointer)["snapshot"], second)

    def test_restore_rejects_another_stream(self):
        other = self.root / "other"
        target = sync(dict(SOURCE, id="other"), other)["snapshot"]
        shutil.copytree(other / "snapshots" / target, self.root / "snapshots" / target)
        with self.assertRaises(ValueError):
            synchronize.restore(target, self.root, self.first)
        self.assertEqual(self.pointer.read_bytes(), self.original)

    def test_interrupted_receipt_write_restores_with_no_more_writes(self):
        write = Path.write_text
        exhausted = False

        def full_disk(path, data, *args, **kwargs):
            nonlocal exhausted
            if exhausted or self.pointer.read_bytes() != self.original:
                if exhausted:
                    raise OSError("disk full")
                exhausted = True
                write(path, data[:9], *args, **kwargs)
                raise OSError("disk full")
            return write(path, data, *args, **kwargs)

        with patch.object(Path, "write_text", full_disk):
            with self.assertRaisesRegex(OSError, "disk full"):
                sync(self.new, self.root, self.first)
        self.assertEqual(self.pointer.read_bytes(), self.original)
        self.assertEqual(self.latest(), "failed")
        self.assertFalse(self.lock.exists())
        self.assertEqual(sync(self.new, self.root, self.first)["status"], "updated")

    def test_interrupted_provisional_never_publishes_partial_json(self):
        write = Path.write_text

        def interrupt(path, data, *args, **kwargs):
            if '"result":"cancelled"' in data:
                write(path, data[:9], *args, **kwargs)
                raise KeyboardInterrupt()
            return write(path, data, *args, **kwargs)

        with patch.object(Path, "write_text", interrupt):
            with self.assertRaises(KeyboardInterrupt):
                sync(self.new, self.root, self.first)
        self.assertEqual(self.pointer.read_bytes(), self.original)
        self.assertEqual(list((self.root / "receipts").iterdir()), [self.prior])
        self.assertFalse(self.lock.exists())

    def test_unfinished_recovery_blocks_new_writers(self):
        replace = os.replace
        write = Path.write_text

        def fail_restore(src, dst):
            if dst == self.pointer and self.pointer.read_bytes() != self.original:
                raise OSError("restore failed")
            return replace(src, dst)

        def fail_success(path, data, *args, **kwargs):
            if '"result":"success"' in data:
                raise OSError("success failed")
            return write(path, data, *args, **kwargs)

        with patch("synchronize.os.replace", side_effect=fail_restore), \
                patch.object(Path, "write_text", fail_success):
            with self.assertRaisesRegex(OSError, "restore failed"):
                sync(self.new, self.root, self.first)
        self.assertTrue(self.lock.is_dir())
        self.assertEqual((self.lock / "previous.json").read_bytes(), self.original)
        self.assertEqual(self.latest(), "cancelled")
        with self.assertRaises(FileExistsError):
            sync(SOURCE, self.root, load(self.pointer)["snapshot"])

    def test_failure_receipt_must_finish_before_unlock(self):
        replace = os.replace

        def fail_receipts(src, dst):
            if dst.parent == self.root / "receipts" and load(src)["result"] in ("success", "failed"):
                raise OSError("receipt blocked")
            return replace(src, dst)

        with patch("synchronize.os.replace", side_effect=fail_receipts):
            with self.assertRaisesRegex(OSError, "receipt blocked"):
                sync(self.new, self.root, self.first)
        self.assertEqual(self.pointer.read_bytes(), self.original)
        self.assertEqual(self.latest(), "cancelled")
        self.assertTrue(self.lock.is_dir())
        marker = load(self.lock / "recovery-required.json")
        self.assertEqual(marker["before"]["snapshot"], self.first)
        self.assertEqual(load(self.root / "receipts" / marker["receipt"])["result"], "cancelled")
        with self.assertRaises(FileExistsError):
            sync(SOURCE, self.root, self.first)
        # Even if someone moves the lock, a cancelled record blocks replay.
        self.lock.rename(self.root / "held")
        with self.assertRaisesRegex(ValueError, "unresolved transaction"):
            sync(SOURCE, self.root, self.first)

    def test_interrupt_after_first_pointer_rename(self):
        root = self.root / "fresh"
        replace = os.replace

        def interrupt(src, dst):
            replace(src, dst)
            if dst == root / "current.json":
                raise KeyboardInterrupt()

        with patch("synchronize.os.replace", side_effect=interrupt):
            with self.assertRaises(KeyboardInterrupt):
                sync(SOURCE, root)
        self.assertFalse((root / "current.json").exists())
        self.assertFalse((root / ".sync-lock").exists())
        self.assertEqual(load(next((root / "receipts").iterdir()))["result"], "failed")


if __name__ == "__main__":
    unittest.main()
