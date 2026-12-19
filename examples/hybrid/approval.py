"""用条件更新竞争审批权。跨服务写入不持有 Python 数据库事务。"""
from sqlalchemy import update

from production.jobs import Conflict, Store, jobs


class HybridStore(Store):
    def approve(self, owner, uid, receipts=None):
        c = jobs.c
        row = self.get(owner, uid)
        if row is None:
            return None
        expected = sum(r["status"] == "review" for r in row["results"])
        if not expected:
            raise Conflict
        if row["status"] == "SUCCEEDED" and row["receipts"]:
            if receipts is None or receipts == row["receipts"]:
                return row
            raise Conflict
        if receipts is None:
            if row["status"] == "APPROVING":
                return row
            if row["status"] != "WAITING_APPROVAL":
                raise Conflict
            source = "WAITING_APPROVAL"
            changes = {"status": "APPROVING"}
        else:
            if row["status"] != "APPROVING":
                raise Conflict
            if len(receipts) != expected or len(set(receipts)) != expected:
                raise Conflict
            source = "APPROVING"
            changes = {"status": "SUCCEEDED", "receipts": receipts}
        with self.engine.begin() as db:
            db.execute(update(jobs).where(
                c.owner == owner, c.id == uid, c.status == source
            ).values(**changes))
        current = self.get(owner, uid)
        if current["status"] == "APPROVING" and receipts is None:
            return current
        if current["status"] == "SUCCEEDED" and current["receipts"]:
            if receipts is None or current["receipts"] == receipts:
                return current
        raise Conflict
