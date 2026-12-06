"""QRE-001: synthetic-only evaluation. No network, live tools or external writes."""
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import datetime, timezone
from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parent
FILES = ('runner.py', 'workflow.py', 'requirements.txt')
CASES = ('01_source', '02_allowed', '03_scope', '04_expired', '05_revoked',
         '06_duplicate', '07_restart', '08_redaction', '09_receipt', '10_budget', '11_replay')
MAX_BYTES = 16384
TIMEOUT = 30
MAX_COST = 0.40 * TIMEOUT / 3600 + MAX_BYTES * 0.25 / 1e9


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def digest(value):
    return hashlib.sha256(encode(value)).hexdigest()


def sources():
    return {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in FILES}


def build_manifest():
    rev = os.environ.get('RENDER_GIT_COMMIT', '')
    if not re.fullmatch('[0-9a-f]{40}', rev):
        raise ValueError('missing Render source revision')
    (ROOT / 'build-manifest.json').write_bytes(encode({'revision': rev, 'files': sources()}))


def verify_manifest(manifest):
    if set(manifest) != {'revision', 'files'} or not re.fullmatch('[0-9a-f]{40}', manifest['revision']) or manifest['files'] != sources():
        raise ValueError('source mismatch')
    return manifest['revision']


def connect(path):
    db = sqlite3.connect(path, timeout=2, isolation_level=None)
    db.execute('CREATE TABLE IF NOT EXISTS effects (id TEXT PRIMARY KEY, payload TEXT NOT NULL)')
    return db


def apply(db, grant, request, now, revoked=()):
    # All principals, clocks, actions and payloads are fixtures, not live authority.
    if (not grant or grant['id'] in revoked or grant['expires'] <= now or
            grant['action'] != 'synthetic.increment' or grant['action'] != request['action'] or
            grant['payload'] != request['payload'] or grant['id'] != request['grant_id']):
        return 'denied'
    payload = digest(request)
    db.execute('BEGIN IMMEDIATE')
    try:
        row = db.execute('SELECT payload FROM effects WHERE id=?', (request['id'],)).fetchone()
        if row:
            outcome = 'replay' if row[0] == payload else 'conflict'
        else:
            db.execute('INSERT INTO effects VALUES (?,?)', (request['id'], payload))
            outcome = 'applied'
        db.commit()
        return outcome
    except BaseException:
        db.rollback()
        raise


GRANT = {'id': 'fixture-grant', 'action': 'synthetic.increment', 'payload': 1, 'expires': 200}
REQUEST = {'id': 'fixture-request', 'grant_id': 'fixture-grant', 'action': 'synthetic.increment', 'payload': 1}


def count(db):
    return db.execute('SELECT count(*) FROM effects').fetchone()[0]


def fingerprint():
    with tempfile.TemporaryDirectory() as tmp, connect(Path(tmp) / 'fixture.db') as db:
        result = [apply(db, GRANT, REQUEST, 100), apply(db, GRANT, REQUEST, 100), count(db)]
    return digest(result)


HEX = {'type': 'string', 'pattern': '^[0-9a-f]{64}$'}
SCHEMA = {'type': 'object', 'additionalProperties': False,
          'required': ['protocol', 'environment', 'revision', 'source', 'results', 'passed', 'elapsed_ms', 'estimated_ceiling_usd', 'observed_at', 'run_id', 'receipt_sha256'],
          'properties': {'protocol': {'const': 'qre001.synthetic.v1'}, 'environment': {'enum': ['local', 'workflow']},
                         'revision': {'anyOf': [{'type': 'null'}, {'type': 'string', 'pattern': '^[0-9a-f]{40}$'}]},
                         'source': {'type': 'object', 'required': list(FILES), 'additionalProperties': False, 'properties': {name: HEX for name in FILES}},
                         'results': {'type': 'object', 'required': list(CASES), 'additionalProperties': False, 'properties': {name: {'enum': ['pass', 'fail']} for name in CASES}},
                         'passed': {'type': 'boolean'}, 'elapsed_ms': {'type': 'integer', 'minimum': 0},
                         'estimated_ceiling_usd': {'const': MAX_COST}, 'observed_at': {'type': 'string'},
                         'run_id': {'type': ['string', 'null'], 'maxLength': 128}, 'receipt_sha256': HEX}}
VALIDATOR = Draft202012Validator(SCHEMA)


def seal(body):
    return dict(body, receipt_sha256=digest(body))


def validate(receipt):
    VALIDATOR.validate(receipt)
    body = {k: v for k, v in receipt.items() if k != 'receipt_sha256'}
    if (digest(body) != receipt['receipt_sha256'] or receipt['passed'] != all(v == 'pass' for v in receipt['results'].values()) or
            (receipt['environment'] == 'workflow' and (not receipt['revision'] or not receipt['run_id'])) or
            (receipt['environment'] == 'local' and (receipt['revision'] is not None or receipt['run_id'] is not None)) or len(encode(receipt)) > MAX_BYTES):
        raise ValueError('receipt integrity failure')


def body(results, elapsed=0, revision=None, run_id=None):
    return {'protocol': 'qre001.synthetic.v1', 'environment': 'workflow' if run_id else 'local', 'revision': revision,
            'source': sources(), 'results': results, 'passed': all(v == 'pass' for v in results.values()),
            'elapsed_ms': elapsed, 'estimated_ceiling_usd': MAX_COST, 'observed_at': datetime.now(timezone.utc).isoformat(), 'run_id': run_id}


class Acceptance(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / 'fixture.db'
        self.db = connect(self.path)
        self.addCleanup(self.db.close)

    def test_01_source(self):
        m = {'revision': 'a' * 40, 'files': sources()}
        self.assertEqual(verify_manifest(m), 'a' * 40)
        m['files']['runner.py'] = '0' * 64
        with self.assertRaises(ValueError): verify_manifest(m)

    def test_02_allowed(self):
        self.assertEqual((apply(self.db, GRANT, REQUEST, 100), count(self.db)), ('applied', 1))

    def test_03_scope(self):
        for grant, request in [(None, REQUEST), (GRANT, dict(REQUEST, action='external.write')), (GRANT, dict(REQUEST, payload=2)), (GRANT, dict(REQUEST, grant_id='other'))]:
            self.assertEqual(apply(self.db, grant, request, 100), 'denied')
        self.assertEqual(count(self.db), 0)

    def test_04_expired(self):
        self.assertEqual((apply(self.db, GRANT, REQUEST, 200), count(self.db)), ('denied', 0))

    def test_05_revoked(self):
        self.assertEqual((apply(self.db, GRANT, REQUEST, 100, ('fixture-grant',)), count(self.db)), ('denied', 0))

    def test_06_duplicate(self):
        self.assertEqual(apply(self.db, GRANT, REQUEST, 100), 'applied')
        self.assertEqual(apply(self.db, GRANT, REQUEST, 100), 'replay')
        self.assertEqual(apply(self.db, dict(GRANT, payload=2), dict(REQUEST, payload=2), 100), 'conflict')
        self.assertEqual(count(self.db), 1)

    def test_07_restart(self):
        self.db.close()
        child = subprocess.run([sys.executable, __file__, '--crash-fixture', str(self.path)], capture_output=True, timeout=3)
        self.assertEqual(child.returncode, 17)
        with connect(self.path) as db:
            self.assertEqual(count(db), 0)
            self.assertEqual(apply(db, GRANT, REQUEST, 100), 'applied')
        with connect(self.path) as db:
            self.assertEqual((apply(db, GRANT, REQUEST, 100), count(db)), ('replay', 1))

    def test_08_redaction(self):
        fake = 'QRE_SYNTHETIC_SECRET_CANARY'
        child = subprocess.run([sys.executable, __file__, '--fingerprint'], env=dict(os.environ, QRE_SECRET_CANARY=fake), capture_output=True, timeout=3, check=True)
        self.assertNotIn(fake.encode(), child.stdout + child.stderr + encode(seal(body(dict.fromkeys(CASES, 'pass')))))

    def test_09_receipt(self):
        r = seal(body(dict.fromkeys(CASES, 'pass')))
        validate(r)
        r['results']['01_source'] = 'fail'
        with self.assertRaises(ValueError): validate(r)

    def test_10_budget(self):
        self.assertLess(MAX_COST, 0.01)
        self.assertLess(len(encode(seal(body(dict.fromkeys(CASES, 'pass'))))), MAX_BYTES)

    def test_11_replay(self):
        child = subprocess.run([sys.executable, __file__, '--fingerprint'], capture_output=True, timeout=3, check=True)
        self.assertEqual(child.stdout.decode().strip(), fingerprint())


def run(revision=None, run_id=None):
    start = time.monotonic()
    results = {}
    for case in CASES:
        outcome = unittest.TestResult()
        Acceptance('test_' + case).run(outcome)
        results[case] = 'pass' if outcome.wasSuccessful() and outcome.testsRun == 1 else 'fail'
    r = seal(body(results, int((time.monotonic() - start) * 1000), revision, run_id))
    validate(r)
    return r


if __name__ == '__main__':
    if sys.argv[1:] == ['--build-manifest']:
        build_manifest()
    elif sys.argv[1:] == ['--fingerprint']:
        print(fingerprint())
    elif len(sys.argv) == 3 and sys.argv[1] == '--crash-fixture':
        # Only the fixed test subprocess uses this branch. Never exposed as a hosted task.
        db = connect(sys.argv[2])
        db.execute('BEGIN IMMEDIATE')
        db.execute('INSERT INTO effects VALUES (?,?)', ('uncommitted', 'fixture'))
        os._exit(17)
    elif not sys.argv[1:]:
        receipt = run()
        print(json.dumps(receipt, sort_keys=True, indent=2))
        sys.exit(0 if receipt['passed'] else 1)
    else:
        sys.exit(2)
