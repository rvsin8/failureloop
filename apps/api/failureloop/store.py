from __future__ import annotations
import json
import sqlite3
import time
import uuid
from contextlib import contextmanager
from pathlib import Path
from .engine import ContractError, digest

MIGRATION = """
PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS schema_migrations(version INTEGER PRIMARY KEY);
INSERT OR IGNORE INTO schema_migrations VALUES(1);
CREATE TABLE IF NOT EXISTS records(id TEXT PRIMARY KEY,kind TEXT NOT NULL,payload TEXT NOT NULL,revision INTEGER NOT NULL DEFAULT 1,frozen INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS record_history(id TEXT NOT NULL,revision INTEGER NOT NULL,payload TEXT NOT NULL,frozen INTEGER NOT NULL,PRIMARY KEY(id,revision));
CREATE INDEX IF NOT EXISTS records_kind ON records(kind);
CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY,payload TEXT NOT NULL,payload_hash TEXT NOT NULL,idem_key TEXT UNIQUE,status TEXT NOT NULL,processed INTEGER NOT NULL DEFAULT 0,total INTEGER NOT NULL,lease_until REAL NOT NULL DEFAULT 0,cancel INTEGER NOT NULL DEFAULT 0,created REAL NOT NULL,started REAL,error TEXT,result TEXT);
CREATE TABLE IF NOT EXISTS job_items(job_id TEXT NOT NULL,image_id TEXT NOT NULL,configuration_hash TEXT NOT NULL,slot TEXT NOT NULL,result TEXT NOT NULL,PRIMARY KEY(job_id,image_id,configuration_hash,slot));
CREATE TABLE IF NOT EXISTS prediction_cache(image_hash TEXT NOT NULL,configuration_hash TEXT NOT NULL,result TEXT NOT NULL,PRIMARY KEY(image_hash,configuration_hash));
"""

def new_id(prefix):
    return prefix+"_"+uuid.uuid4().hex[:16]

class Store:
    def __init__(self, root):
        self.root=Path(root).resolve()
        (self.root/"images").mkdir(parents=True,exist_ok=True)
        self.path=self.root/"failureloop.sqlite3"
        with self.connect() as db:
            db.executescript(MIGRATION)
            # Serialize the versioned upgrade so two starting processes cannot
            # race the ALTER TABLE. Existing jobs and committed items survive.
            db.execute("BEGIN IMMEDIATE")
            if "claim_epoch" not in {r[1] for r in db.execute("PRAGMA table_info(jobs)")}:
                db.execute("ALTER TABLE jobs ADD COLUMN claim_epoch INTEGER NOT NULL DEFAULT 0")
            if "native_cache_key" not in {r[1] for r in db.execute("PRAGMA table_info(job_items)")}:
                db.execute("ALTER TABLE job_items ADD COLUMN native_cache_key TEXT")
            db.execute("INSERT OR IGNORE INTO schema_migrations VALUES(2)")

    @contextmanager
    def connect(self):
        db=sqlite3.connect(self.path,timeout=30)
        db.row_factory=sqlite3.Row
        try:
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def put(self,kind,payload,identifier=None):
        identifier=identifier or new_id(kind)
        payload={**payload,"id":identifier,"schema_version":1}
        with self.connect() as db:
            db.execute("INSERT INTO records(id,kind,payload) VALUES(?,?,?)",(identifier,kind,json.dumps(payload,allow_nan=False)))
        return self.get(identifier,kind)

    def get(self,identifier,kind=None):
        with self.connect() as db:
            row=db.execute("SELECT * FROM records WHERE id=?",(identifier,)).fetchone()
        if row is None or (kind and row["kind"]!=kind):
            raise ContractError("NOT_FOUND","Unknown identifier.",identifier)
        return {**json.loads(row["payload"]),"revision":row["revision"],"frozen":bool(row["frozen"])}

    def list(self,kind):
        with self.connect() as db:
            ids=[r[0] for r in db.execute("SELECT id FROM records WHERE kind=? ORDER BY rowid DESC",(kind,))]
        return [self.get(i,kind) for i in ids]

    def revise(self,identifier,payload,expected_revision=None,freeze=False):
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row=db.execute("SELECT * FROM records WHERE id=?",(identifier,)).fetchone()
            if not row:
                raise ContractError("NOT_FOUND","Unknown identifier.")
            if row["frozen"]:
                raise ContractError("FROZEN_REVISION","Frozen evidence cannot be edited. Create another suite.")
            if expected_revision is not None and row["revision"]!=expected_revision:
                raise ContractError("REVISION_CONFLICT","The record changed; reload before saving.")
            db.execute("INSERT INTO record_history(id,revision,payload,frozen) VALUES(?,?,?,?)",(identifier,row["revision"],row["payload"],row["frozen"]))
            db.execute("UPDATE records SET payload=?,revision=revision+1,frozen=? WHERE id=?",(json.dumps(payload,allow_nan=False),int(freeze),identifier))
        return self.get(identifier)

    def enqueue(self,payload,total,idem_key):
        ph=digest(payload)
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            existing=db.execute("SELECT * FROM jobs WHERE idem_key=?",(idem_key,)).fetchone() if idem_key else None
            if existing:
                if existing["payload_hash"]!=ph:
                    raise ContractError("IDEMPOTENCY_CONFLICT","This Idempotency-Key was already used with another payload.")
                return self.job(existing["id"])
            identifier=new_id("job")
            db.execute("INSERT INTO jobs(id,payload,payload_hash,idem_key,status,total,created) VALUES(?,?,?,?,?,?,?)",(identifier,json.dumps(payload),ph,idem_key,"queued",total,time.time()))
        return self.job(identifier)

    def job(self,identifier):
        with self.connect() as db:
            r=db.execute("SELECT * FROM jobs WHERE id=?",(identifier,)).fetchone()
        if not r:
            raise ContractError("NOT_FOUND","Unknown job.")
        d=dict(r)
        for key in ("payload","result","error"):
            d[key]=json.loads(d[key]) if d[key] else None
        return d

    def jobs(self):
        with self.connect() as db:
            ids=[r[0] for r in db.execute("SELECT id FROM jobs ORDER BY created DESC")]
        return [self.job(i) for i in ids]

    def claim(self,lease_seconds=120):
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            r=db.execute("SELECT id FROM jobs WHERE status='queued' OR (status='running' AND lease_until<?) ORDER BY created LIMIT 1",(time.time(),)).fetchone()
            if not r:return None
            db.execute("UPDATE jobs SET status='running',lease_until=?,started=COALESCE(started,?),claim_epoch=claim_epoch+1 WHERE id=?",(time.time()+lease_seconds,time.time(),r[0]))
        return self.job(r[0])

    def update_job(self,identifier,**values):
        allowed={"status","processed","lease_until","cancel","error","result"}
        if not set(values)<=allowed:raise ValueError("Invalid job fields")
        converted={k:json.dumps(v) if k in {"error","result"} else v for k,v in values.items()}
        with self.connect() as db:
            db.execute("UPDATE jobs SET "+",".join(k+"=?" for k in converted)+" WHERE id=?",[*converted.values(),identifier])

    def request_cancel(self, identifier):
        # Check and update in the same statement: a completed job must not be
        # resurrected by a cancel request that read its previous running state.
        with self.connect() as db:
            db.execute("""UPDATE jobs SET cancel=1,
                       status=CASE WHEN status='queued' THEN 'cancelled' ELSE status END
                       WHERE id=? AND status IN ('queued','running')""", (identifier,))
        return self.job(identifier)

    def finish_claim(self, identifier, epoch, status, *, error=None, result=None):
        if status not in {"succeeded", "failed", "cancelled", "partial"}:
            raise ValueError("Invalid terminal status")
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row=db.execute("SELECT status,claim_epoch,cancel,processed,total FROM jobs WHERE id=?",
                           (identifier,)).fetchone()
            if not row or row["status"]!="running" or row["claim_epoch"]!=epoch:
                return False
            if row["cancel"]:
                status,error,result="cancelled",None,None
            if status=="succeeded" and row["processed"]!=row["total"]:
                raise ContractError("INCOMPLETE_JOB", "Cannot succeed before all items are committed.")
            db.execute("UPDATE jobs SET status=?,error=?,result=?,lease_until=0 WHERE id=?",
                       (status,json.dumps(error,allow_nan=False),json.dumps(result,allow_nan=False),identifier))
            return True

    def job_item(self, job_id, image_id, configuration_hash, slot, *, cache_key=None):
        with self.connect() as db:
            r=db.execute("""SELECT result FROM job_items WHERE job_id=? AND image_id=?
                         AND configuration_hash=? AND slot=? AND native_cache_key IS ?""",
                         (job_id,image_id,configuration_hash,slot,cache_key)).fetchone()
        return json.loads(r[0]) if r else None

    def save_result(self,job_id,image_id,image_hash,configuration_hash,slot,result,*,epoch,cache_key=None):
        encoded=json.dumps(result,allow_nan=False)
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row=db.execute("SELECT status,claim_epoch,cancel FROM jobs WHERE id=?",(job_id,)).fetchone()
            if not row or row["status"]!="running" or row["claim_epoch"]!=epoch:
                return False
            if row["cancel"]:
                db.execute("UPDATE jobs SET status='cancelled',lease_until=0 WHERE id=?",(job_id,))
                return False
            db.execute("""INSERT INTO job_items(job_id,image_id,configuration_hash,slot,result,native_cache_key)
                       VALUES(?,?,?,?,?,?) ON CONFLICT(job_id,image_id,configuration_hash,slot)
                       DO UPDATE SET result=excluded.result,native_cache_key=excluded.native_cache_key
                       WHERE job_items.native_cache_key IS NOT excluded.native_cache_key""",
                       (job_id,image_id,configuration_hash,slot,encoded,cache_key))
            if cache_key is not None:
                db.execute("INSERT OR IGNORE INTO prediction_cache VALUES(?,?,?)",(image_hash,cache_key,encoded))
            n=db.execute("SELECT COUNT(*) FROM job_items WHERE job_id=?",(job_id,)).fetchone()[0]
            db.execute("UPDATE jobs SET processed=?,lease_until=? WHERE id=?",(n,time.time()+120,job_id))
        return True

    def cached(self,image_hash,configuration_hash):
        with self.connect() as db:
            r=db.execute("SELECT result FROM prediction_cache WHERE image_hash=? AND configuration_hash=?",(image_hash,configuration_hash)).fetchone()
        return json.loads(r[0]) if r else None
