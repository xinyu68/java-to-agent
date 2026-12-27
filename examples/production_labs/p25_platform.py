"""两个业务执行位的离散时钟。输入、时钟和费用都是合成样本。"""

from dataclasses import dataclass

from production_labs.p12_budget import Wallet


# region clients
@dataclass(frozen=True)
class Client:
    name: str
    capability: str
    quota: int
    price: int
    duration: int
    max_wait: int


ONLINE = Client("online", "stream", 30, 10, 2, 2)
BATCH = Client("batch", "schema", 24, 8, 6, 24)
CLIENTS = {"desk-service": ONLINE, "eval-worker": BATCH}


def identify(principal):
    # 参数代表服务端已经验证的主体，不从业务请求体读取租户。
    if principal not in CLIENTS:
        raise PermissionError("调用方未登记")
    return CLIENTS[principal]
# endregion clients


@dataclass(frozen=True)
class Job:
    key: str
    principal: str
    at: int
    cancel: int | None = None

    @property
    def owner(self):
        return identify(self.principal)


# region traffic
LOAD = (
    Job("B1", "eval-worker", 0),
    Job("B2", "eval-worker", 0),
    Job("B3", "eval-worker", 0),
    Job("B4", "eval-worker", 1),
    Job("O1", "desk-service", 1),
    Job("O2", "desk-service", 2),
    Job("O3", "desk-service", 3, cancel=4),
)
# endregion traffic


# region pick
def pick(pending, active, separate):
    if len(active) >= 2:
        return None
    for task in pending:
        if separate and any(run.owner == task.owner for run in active):
            continue
        return task
    return None
# endregion pick


def simulate(separate, jobs=LOAD):
    if len({job.key for job in jobs}) != len(jobs):
        raise ValueError("回放样本存在重复编号")
    wallets = {client.name: Wallet(client.quota) for client in (ONLINE, BATCH)}
    pending, active, results, history = [], {}, {}, []

    def finish(task, status, now):
        start = active.pop(task, None)
        bill = task.owner.price if start is not None else 0
        wallets[task.owner.name].settle(task.key, bill)
        results[task.key] = {"status": status, "start": start, "end": now, "cost": bill}

    last = max((job.at for job in jobs), default=0)
    for now in range(last + 40):
        for job, start in list(active.items()):
            if now >= start + job.owner.duration:
                finish(job, "done", now)
            elif job.cancel is not None and now >= job.cancel:
                finish(job, "cancelled", now)
        for job in jobs:
            if job.at == now:
                if wallets[job.owner.name].reserve(job.key, job.owner.price):
                    pending.append(job)
                else:
                    results[job.key] = {"status": "quota", "start": None, "end": now, "cost": 0}
        # region wait
        for job in list(pending):
            cancelled = job.cancel is not None and now >= job.cancel
            if cancelled or now - job.at > job.owner.max_wait:
                pending.remove(job)
                finish(job, "cancelled" if cancelled else "timeout", now)
        while (job := pick(pending, active, separate)) is not None:
            pending.remove(job)
            active[job] = now
        # endregion wait
        history.append([now, [job.key for job in active], [job.key for job in pending]])
        if len(results) == len(jobs):
            break
    if len(results) != len(jobs):
        raise RuntimeError("回放未完成")
    invoices = {name: {"spent": sum(w.spent.values()), "free": w.free,
                       "pending": sum(w.pending.values())} for name, w in wallets.items()}
    return {"jobs": results, "invoices": invoices, "trace": history}
