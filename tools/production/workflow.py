"""Durable workflow state. No network calls or model dependencies.

Laptop port 28/10/2026 from VPS3: QA limit 10 (owner rule), Windows locks (winlock).
"""
import hashlib
import json
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path

from winlock import file_lock, ensure_tool_path

ensure_tool_path()

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
POLICY = {"qa_max_attempts": 10, "timeout_retries": 1, "sheet_max_attempts": 3}


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def record_production_delivery(job, version, receipt, database=None):
    """Maintenance may finish delivery after the production worker already returned."""
    store = Store(database)
    try:
        if not store.db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='production_jobs'").fetchone():
            return
        with store.transaction():
            row = store.db.execute('SELECT * FROM production_jobs WHERE job=? AND version=?', (job, version)).fetchone()
            if not row or row['step'] != 'delivery' or row['state'] not in ('RUNNING', 'READY_LOCAL_DELIVERY_PENDING'):
                return
            payload = json.loads(row['payload'])
            if payload.get('pilot'):
                return
            payload.update(sheet_receipt=receipt, completed_at=time.time(), error=None)
            store.db.execute('UPDATE production_jobs SET state=?,payload=?,updated=? WHERE job=?',
                             ('READY_FOR_REVIEW', json.dumps(payload, ensure_ascii=False), time.time(), job))
            title = payload.get('title', job)
            store.enqueue('production:' + digest([job, version, 'READY_FOR_REVIEW']),
                          f'Video "{title}" ({version}): \u0111\u00e3 ki\u1ec3m tra ch\u1ea5t l\u01b0\u1ee3ng. '
                          f'Anh xem t\u1ea1i {receipt["link"]} v\u00e0 duy\u1ec7t k\u00eanh \u0111\u0103ng tr\u00ean Sheet.')
    finally:
        store.db.close()


def file_hash(path):
    h = hashlib.sha256()
    with open(path, "rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


class Store:
    def __init__(self, path=None):
        path = Path(path or ROOT / "state" / "workflow.sqlite3")
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path, timeout=30, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA synchronous=FULL")
        self.db.executescript('''
        CREATE TABLE IF NOT EXISTS deliveries (
          id TEXT PRIMARY KEY, sheet TEXT NOT NULL, row_no INTEGER NOT NULL,
          channel TEXT NOT NULL, payload TEXT NOT NULL, state TEXT NOT NULL,
          url TEXT, error TEXT, sheet_synced INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS outbox (
          id TEXT PRIMARY KEY, text TEXT NOT NULL, sent INTEGER NOT NULL DEFAULT 0,
          attempts INTEGER NOT NULL DEFAULT 0, next_at REAL NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS qa (
          job TEXT NOT NULL, step TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0,
          timeouts INTEGER NOT NULL DEFAULT 0, state TEXT NOT NULL DEFAULT 'READY',
          ticket TEXT, artifact TEXT, report TEXT, PRIMARY KEY(job,step));
        CREATE TABLE IF NOT EXISTS qa_results (
          ticket TEXT PRIMARY KEY, result TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS baselines (
          id TEXT PRIMARY KEY, payload TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS runs (
          id TEXT PRIMARY KEY, row_no INTEGER NOT NULL, channels TEXT NOT NULL,
          state TEXT NOT NULL, result TEXT);
        CREATE TABLE IF NOT EXISTS publish_schedule (
          id TEXT PRIMARY KEY, payload TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS renders (
          job TEXT PRIMARY KEY, input_hash TEXT NOT NULL, command_hash TEXT NOT NULL,
          state TEXT NOT NULL, outputs TEXT, returncode INTEGER);
        CREATE TABLE IF NOT EXISTS timings (
          id TEXT PRIMARY KEY, job TEXT NOT NULL, stage TEXT NOT NULL,
          started REAL NOT NULL, elapsed REAL, status TEXT NOT NULL);
        ''')

    @contextmanager
    def transaction(self):
        self.db.execute("BEGIN IMMEDIATE")
        try:
            yield
            self.db.execute("COMMIT")
        except BaseException:
            self.db.execute("ROLLBACK")
            raise

    def enqueue(self, key, text):
        self.db.execute("INSERT OR IGNORE INTO outbox(id,text) VALUES (?,?)", (key, text[:4000]))

    @contextmanager
    def measure(self, job, stage):
        import uuid
        key, start = uuid.uuid4().hex, time.perf_counter()
        self.db.execute("INSERT INTO timings VALUES (?,?,?,?,NULL,'RUNNING')", (key, job, stage, time.time()))
        status = "OK"
        try:
            yield
        except BaseException:
            status = "ERROR"
            raise
        finally:
            self.db.execute("UPDATE timings SET elapsed=?,status=? WHERE id=?", (time.perf_counter() - start, status, key))

    def flush(self, send):
        # The maintenance process and foreground CLI serialize flushes with the publish lock.
        for row in self.db.execute("SELECT * FROM outbox WHERE sent=0 AND next_at<=?", (time.time(),)).fetchall():
            try:
                ok = bool(send(row["text"]))
            except Exception:
                ok = False
            self.db.execute("UPDATE outbox SET sent=?, attempts=attempts+1,next_at=? WHERE id=?",
                            (int(ok), time.time() + min(3600, 30 * 2 ** min(row["attempts"], 7)), row["id"]))

    def qa_begin(self, job, step, artifact):
        import uuid
        if step not in ("pre", "post") or not job or not artifact:
            raise ValueError("job, step pre|post and artifact hash required")
        with self.transaction():
            self.db.execute("INSERT OR IGNORE INTO qa(job,step) VALUES (?,?)", (job, step))
            row = dict(self.db.execute("SELECT * FROM qa WHERE job=? AND step=?", (job, step)).fetchone())
            if row["state"] in ("RUNNING", "STOPPED_QA_LIMIT", "BLOCKED_TIMEOUT"):
                raise ValueError("QA blocked: " + row["state"])
            if row["state"] == "QA_PASS" and row["artifact"] == artifact:
                return dict(row, cached=True)
            if row["attempts"] >= POLICY["qa_max_attempts"]:
                raise ValueError("QA limit reached; owner intervention required")
            ticket = uuid.uuid4().hex
            self.db.execute("UPDATE qa SET state='RUNNING',ticket=?,artifact=? WHERE job=? AND step=?",
                            (ticket, artifact, job, step))
            self.db.execute("INSERT INTO timings VALUES (?,?,?,?,NULL,'RUNNING')", (ticket, job, "qa-" + step, time.time()))
            return {"ticket": ticket, "attempt": row["attempts"] + 1, "max_attempts": POLICY["qa_max_attempts"], "state": "RUNNING"}

    def qa_finish(self, ticket, verdict, report):
        if verdict not in ("QA_PASS", "NEEDS_REVISION", "TIMEOUT") or not report.strip():
            raise ValueError("Valid verdict and report required")
        with self.transaction():
            old = self.db.execute("SELECT result FROM qa_results WHERE ticket=?", (ticket,)).fetchone()
            if old:
                result = json.loads(old[0])
                if result["verdict"] != verdict or result["report"] != report:
                    raise ValueError("Ticket already finalized with a different result")
                return result
            row = self.db.execute("SELECT * FROM qa WHERE ticket=? AND state='RUNNING'", (ticket,)).fetchone()
            if not row:
                raise ValueError("Unknown or completed QA ticket")
            attempts, timeouts = row["attempts"], row["timeouts"]
            if verdict == "TIMEOUT":
                timeouts += 1
                state = "READY" if timeouts <= POLICY["timeout_retries"] else "BLOCKED_TIMEOUT"
            else:
                attempts += 1
                timeouts = 0
                state = verdict
                if verdict == "NEEDS_REVISION" and attempts >= POLICY["qa_max_attempts"]:
                    state = "STOPPED_QA_LIMIT"
            result = dict(job=row["job"], step=row["step"], state=state, attempts=attempts,
                          max_attempts=POLICY["qa_max_attempts"], verdict=verdict, report=report)
            self.db.execute("UPDATE qa SET state=?,attempts=?,timeouts=?,report=? WHERE ticket=?",
                            (state, attempts, timeouts, report, ticket))
            self.db.execute("INSERT INTO qa_results VALUES (?,?)", (ticket, json.dumps(result)))
            self.db.execute("UPDATE timings SET elapsed=?-started,status=? WHERE id=?", (time.time(), verdict, ticket))
            if state in ("STOPPED_QA_LIMIT", "BLOCKED_TIMEOUT"):
                self.enqueue("qa:" + ticket, f"Dung QA: {row['job']} / {row['step']}\n{attempts}/{POLICY['qa_max_attempts']} - {state}\n{report}")
            return result

    def require_qa(self, job, step, artifact):
        row = self.db.execute("SELECT * FROM qa WHERE job=? AND step=?", (job, step)).fetchone()
        if not row or row["state"] != "QA_PASS" or row["artifact"] != artifact:
            raise ValueError("QA_PASS required for this exact artifact: " + step)


@contextmanager
def publish_lock():
    """All local publishing and reconciliation use the same OS lock."""
    with file_lock(HERE / "state" / "publish.lock"):
        yield


@contextmanager
def render_lock(job):
    with file_lock(ROOT / "state" / "render-locks" / (digest(job) + ".lock"), blocking=False,
                   busy_message="Render already running for this job"):
        yield


@contextmanager
def render_capacity():
    """One CPU-heavy render on this laptop across pilot, production and manual jobs."""
    with file_lock(ROOT / 'state' / 'production-render.lock'):
        yield
