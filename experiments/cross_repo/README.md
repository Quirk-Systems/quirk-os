# Synthetic cross-repository projection experiment

The continuation also emits index.html with portable Quirk CSS and supports a
bounded local refresh through synchronize.py. See
[continuation](../../docs/cross-repo/CONTINUATION.md) for commands, checks and limits.

This local adapter emits three **candidate** projections using the existing OS projection envelope. It preserves the source packet inside the pack, hashes canonicalized source content, and records output byte hashes. It calls no service and writes no canon, preferences, or world state. The fixture's fixed generated timestamp is not live execution time.

From the repository root:

```sh
python -m pip install 'jsonschema>=4,<5'
python -m unittest discover -s experiments/cross_repo -p 'test_*.py' -v
python experiments/cross_repo/compiler.py experiments/cross_repo/source.json /tmp/quirk-favor-pack
```

Choose a new output path if it exists. Existing generated edits are preserved. All payload files stage in a temporary sibling directory before rename; failed staging is removed. This demo expects one local writer. Concurrent writers and hostile filesystem changes are not a supported runtime.

Inspect pack.json, music.json, arcade.json, town.json, and receipt.json. The output's source bindings refer to a synthetic fixture revision; canonical_uri remains null because this example is not an admitted source. Unknown extension data survives locally but is never interpreted as permissions.

To try the fiction: on paper, take one extra action now and lose one next turn. Ask “What happened to the debt?” Record the player's actual answer separately. No player test or creative preference has occurred from running the compiler.

Domain importers, host loading, private-source handling, actual event refresh, account identity, and cross-language equivalence remain OPEN. Reject private input rather than pretending this prototype secures a production export. See ../../docs/cross-repo/PLAN.md.

## Local recovery

Use a trusted local filesystem supporting hard links and atomic rename. Select a
verified archived snapshot with the current digest observed under the same stream.

```sh
python experiments/cross_repo/synchronize.py --restore "$SAVED_DIGEST" "$STREAM" --expected-current "$CURRENT_DIGEST"
```

Restore uses archived styles. A normal refresh renders once and includes the
canonical producer receipt hash in the ID, covering all emitted payload bytes.
Existing snapshots remain readable under their original IDs. The first normal
refresh of a legacy snapshot creates a new ID. Each source revision retains one
canonical meaning across releases. These checks detect drift, not hostile forgery.

Respect .sync-lock even when a new pointer or success receipt is visible.
After interruption, confirm the writer has stopped and preserve the entire
stream. Compare recovery-required.json inside the lock with current.json,
the saved snapshots, previous.json when present, and the named receipt.
A cancelled receipt cannot establish publication. Hold for explicit reconciliation
if any step is uncertain. Never delete the lock to force a retry. No automatic
unlock, network transfer, policy change or authority grant occurs.

This procedure covers an interrupted process only. Files and directories are not
flushed to disk in order, so after power loss or an operating-system crash a
success receipt may survive without its pointer update. Treat the stream as
uncertain then and reconcile it by hand, even when no lock remains.

Each new pointer names the transaction that wrote it. A refresh or restore stops
if that success receipt is missing or differs, or if current.json is missing
after any recorded success. Pointers from before transaction IDs need a success
receipt recording the same pointer value. A first publication reports rollback
as unsupported, because there is no prior snapshot to select.

Archives made by another producer version are checked against their recorded
version and snapshot ID; only same-version archives are compiled again. JSON
numbers that would be rounded on load are rejected.
