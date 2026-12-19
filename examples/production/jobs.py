"""一行代表一个批次。用唯一键处理提交重放，用租约代次隔离迟到的写入。"""
from time import time
from uuid import uuid4

from sqlalchemy import (
    JSON,
    Column,
    Float,
    Integer,
    MetaData,
    String,
    Table,
    UniqueConstraint,
    and_,
    create_engine,
    insert,
    or_,
    select,
    update,
)
from sqlalchemy.exc import IntegrityError

metadata = MetaData()
jobs = Table(
    "investigation_jobs", metadata,
    Column("id", String(32), primary_key=True),
    Column("owner", String(20), nullable=False),
    Column("key", String(80), nullable=False),
    Column("body", JSON, nullable=False),
    Column("version", String(16), nullable=False),
    Column("carrier", JSON, nullable=False),
    Column("created", Float, nullable=False),
    Column("status", String(24), nullable=False),
    Column("until", Float, default=0.0),
    Column("attempt", Integer, default=0),
    Column("results", JSON, default=list),
    Column("receipts", JSON, default=list),
    UniqueConstraint("owner", "key"),
)
LEASE = 30
MAX_ATTEMPTS = 3


class Conflict(Exception):
    """同一幂等键对应不同请求，或当前状态不允许该操作。"""


class Store:
    def __init__(self, url, clock=time):
        self.engine = create_engine(url, pool_pre_ping=True)
        self.clock = clock

    def setup(self):
        metadata.create_all(self.engine)

    def get(self, owner, uid):
        with self.engine.connect() as db:
            return db.execute(select(jobs).where(
                jobs.c.id == uid, jobs.c.owner == owner)).mappings().one_or_none()

    def submit(self, owner, key, body, version, carrier):
        uid = uuid4().hex
        try:
            with self.engine.begin() as db:
                db.execute(insert(jobs).values(
                    id=uid, owner=owner, key=key, body=body, version=version,
                    status="QUEUED", created=self.clock(), carrier=carrier))
        except IntegrityError:
            with self.engine.connect() as db:
                row = db.execute(select(jobs).where(
                    jobs.c.owner == owner, jobs.c.key == key)).mappings().one_or_none()
            if row is None:
                raise
            if row["body"] != body:
                raise Conflict from None
            return row
        return self.get(owner, uid)

    def claim(self):
        now = self.clock()
        c = jobs.c
        ready = or_(c.status == "QUEUED", and_(c.status == "RUNNING", c.until <= now))
        with self.engine.begin() as db:
            db.execute(update(jobs).where(ready, c.attempt >= MAX_ATTEMPTS).values(status="FAILED"))
            candidate = select(c.id).where(ready).order_by(c.created, c.id).limit(1)
            if db.dialect.name == "postgresql":
                candidate = candidate.with_for_update(skip_locked=True)
            uid = db.scalar(candidate)
            if uid is None:
                return None
            return db.execute(update(jobs).where(c.id == uid, ready).values(
                status="RUNNING", attempt=c.attempt + 1, until=now + LEASE
            ).returning(jobs)).mappings().one_or_none()

    def save(self, job, **changes):
        now = self.clock()
        with self.engine.begin() as db:
            result = db.execute(update(jobs).where(
                jobs.c.id == job["id"], jobs.c.status == "RUNNING",
                jobs.c.attempt == job["attempt"], jobs.c.until > now
            ).values(until=now + LEASE, **changes))
            return result.rowcount == 1

    def decide(self, owner, uid, action):
        row = self.get(owner, uid)
        if not row:
            return None
        fields = {}
        if action == "approve":
            if row["status"] == "SUCCEEDED" and row["receipts"]:
                return row
            if row["status"] != "WAITING_APPROVAL":
                raise Conflict
            allowed = ["WAITING_APPROVAL"]
            target = "SUCCEEDED"
            fields["receipts"] = [uid + "-" + r["order"] for r in row["results"]
                                  if r["status"] == "review"]
            if not fields["receipts"]:
                raise Conflict
        elif action == "cancel":
            allowed = ["QUEUED", "RUNNING", "WAITING_APPROVAL"]
            target = "CANCELLED"
        else:
            raise Conflict
        with self.engine.begin() as db:
            db.execute(update(jobs).where(jobs.c.owner == owner, jobs.c.id == uid,
                       jobs.c.status.in_(allowed)).values(status=target, **fields))
        latest = self.get(owner, uid)
        if latest["status"] != target or (action == "approve" and not latest["receipts"]):
            raise Conflict
        return latest
