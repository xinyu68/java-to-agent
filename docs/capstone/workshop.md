# 完成一次端到端业务排查

设想今天你接手两笔异常订单。一笔在核对时只有账户流水，另一笔两侧都有记录，金额却差了 500 分。你要给同事一份能重放的调查记录，并说明哪些事实已经确定、哪些还需要人工核实。

下面是一次用合成数据完成的调查记录。从原始数据、判断依据一直到复核后的导出文件，都可以直接对照。最后的完整示例使用 Python 单机版临时数据库。

## 先读四条流水

下面是[下载工程](/workshop.zip)中 `reconcile/sample.csv` 的全部内容。每行依次记录订单号、来源、流水号、整数分、发生时刻和首次可见时刻。

```text [reconcile/sample.csv]
order_id,side,tx_id,cents,occurred,visible
REC-101,account,TX-101,2400,10:00,10:00
REC-101,business,BZ-101,2400,10:01,10:19
REC-102,account,TX-102,5000,10:03,10:03
REC-102,business,BZ-102,4500,10:04,10:04
```

业务日期为 2026-03-01，身份为 demo-a。规则 R02-v1 允许业务侧在扣减发生后 15 分钟内补齐记录。R03-v1 要求金额不一致时列出差额并交人工复核。

在 10:18，REC-101 的业务记录虽然发生于 10:01，但调查者仍然看不到它。到了 10:19，这一行进入可见集合。REC-102 的两行在 10:04 就已全部可见，差额方向始终按账户侧减业务侧计算。

| 排查目标 | 能看到的流水 | 预期结果 | 是否需要复核 |
|---|---|---|---|
| REC-101 · 10:10 | TX-101 | `wait`，10:15 起复查 | 否 |
| REC-101 · 10:18 | TX-101 | `missing`，超过宽限期仍未查到 | 是 |
| REC-101 · 10:19 | TX-101、BZ-101 | `matched`，两侧都是 2400 分 | 否 |
| REC-102 · 10:20 | TX-102、BZ-102 | `amount`，5000 − 4500 = 500 分 | 是 |

注意第一笔的两次调查都可能正确。新数据改变了当前结论，但没有改变 10:18 的可见范围。

## 第一步，建立可重复导入的批次

同一份 CSV 被送到流水管理页两次。第一次导入时数据库里还没有这两笔订单。

| 时刻 | 返回结果 | 10:20 能查到什么 |
|---|---|---|
| 首次导入 | 新增 4 条，重复 0 条 | TX-101、BZ-101、TX-102、BZ-102 |
| 原样再导 | 新增 0 条，重复 4 条 | 仍是这四条，各出现一次 |

服务端用租户和流水号识别重复。重复行的其他字段也必须相同，改了金额再导入会被视为冲突。重复运行过本章的工作区可能从第一次导入就报告 4 条重复。本章末尾的示例使用独立临时库，已有数据不受影响。

## 第二步，回放一笔会改变结论的订单

异常订单页默认只显示需要复核的订单。REC-101 在 10:10 仍处于等待中，在 10:19 已经对齐，两个时刻都不在默认列表里。“全部订单”才会连续显示这三个时刻的变化。

第一份调查使用 10:18，问题是“请先列出证据并解释为什么没有到账”。

```json [第一份报告节选]
{
  "order": "REC-101",
  "at": "10:18",
  "status": "missing",
  "state": "WAITING_REVIEW",
  "evidence": ["TX-101"],
  "rule": "R02-v1"
}
```

第二份调查只改变了查询时刻。10:19 已经能看到 BZ-101，结论为 `matched`。系统监控里有两个不同的任务编号。旧报告的证据仍只有 TX-101，历史复核任务也不会自动关闭。后续查到的凭证和新任务号可以留在旧任务的复核意见中。

::: details 反例 · 如果把 10:18 的业务侧查空改成超时
假如这次没有拿到可信回执，任务依旧需要复核，但状态应为 `unknown`，适用规则为 R05-v1，业务金额与差额均为 `null`。这时不能把 2400 分当成已确定的缺口。
:::

## 第三步，追踪 500 分的差额

另一笔 REC-102 在 10:20 的输入是“请说明金额差额，并给出两侧流水证据”。这次查询成功，报告每个字段都能追溯到一行数据或一条规则。

| 环节 | 核对什么 | 不符时先查哪里 |
|---|---|---|
| 导入 | TX-102 为 5000 分，BZ-102 为 4500 分 | CSV 列顺序、金额单位、重复记录 |
| 查询 | 两笔记录均在 10:20 可见 | `visible` 与查询时刻、查询身份 |
| 对账 | `diff_cents=500`，`status=amount` | 差额方向、去重、业务侧是否真的响应 |
| 规则 | `R03-v1` | 租户和有效日期、检索候选 |
| 报告 | 两条流水证据都出现 | 草稿校验和降级路径 |
| 人工介入 | `state=WAITING_REVIEW` | 任务检查点与待复核列表 |

本次能确认“存在差额”，现有记录无法证明是少记、错单、优惠抵扣还是别的原因。报告中不要编造根因。也不要把“提交复核”写成“已完成补偿”。

## 第四步，重启、复核、导出

工作台进程退出前，这份报告停在待复核。服务重新打开同一个数据目录，按原任务编号找到 REC-102，接收了一条人工意见。系统监控导出的 JSON 如下，省略随机编号和耗时。

```json [复核后的报告节选]
{
  "order": "REC-102",
  "status": "amount",
  "state": "REVIEWED",
  "evidence": ["TX-102", "BZ-102"],
  "rule": "R03-v1",
  "note": "TX-102 与 BZ-102 差额 500 分，等待业务方核实关联关系"
}
```

`REVIEWED` 表示该任务已经记录了人的意见。原始差额仍为 500 分，订单仍属于异常。返回概览后，待复核任务减少一项，异常订单数量可以不变。

::: details 首次提交成功，但浏览器没有收到响应。可以更换意见再试一次吗？
先按任务编号读取记录。如果已保存，核对现有意见。使用同一编号和同一意见重放会返回原记录，换成另一条意见则会被拒绝，避免覆盖先前结论。若要追加说明，应单独设计可追踪的补充记录。
:::

## 三次提交只留下一条意见

下面的示例用短句代替完整意见，便于看出谁覆盖了谁。两个 `TestClient` 分别创建应用实例，第二个实例只通过同一份磁盘记录恢复。真正跨进程的验证见[人工复核与任务恢复](./resume)。

```python
from pathlib import Path
from tempfile import TemporaryDirectory
from fastapi.testclient import TestClient
from reconcile.app import create_app

from reconcile import ledger

content = Path(ledger.__file__).with_name("sample.csv").read_bytes()
with TemporaryDirectory() as temp:
    db = Path(temp) / "work.sqlite3"
    with TestClient(create_app(db)) as client:
        for _ in range(2):
            reply = client.post("/api/import", files={"file": ("sample.csv", content)})
            reply.raise_for_status()
            print(reply.json())
        for at in ("10:18", "10:19"):
            body = {"order": "REC-101", "at": at}
            report = client.post("/api/investigate", json=body).json()
            print(at, report["status"], report["evidence"])
        payload = {"order": "REC-102", "at": "10:20"}
        report = client.post("/api/investigate", json=payload).json()
        assert report["state"] == "WAITING_REVIEW"
        assert report["facts"]["diff_cents"] == 500
        task = "/api/tasks/" + report["task_id"]
    with TestClient(create_app(db)) as client:
        for note in ("保留差额", "改为已平", "保留差额"):
            response = client.post(task + "/resume", json={"note": note})
            print(note, response.status_code)
        saved = client.get(task + "/export").json()
        print(saved["status"], saved["state"], saved["trace"].count("REVIEWED"))
        print(saved["note"], saved["facts"]["diff_cents"], saved["evidence"])
```

```text
{'inserted': 4, 'duplicates': 0}
{'inserted': 0, 'duplicates': 4}
10:18 missing ['TX-101']
10:19 matched ['TX-101', 'BZ-101']
保留差额 200
改为已平 422
保留差额 200
amount REVIEWED 1
保留差额 500 ['TX-102', 'BZ-102']
```

第二个请求格式合法，失败在任务已经复核，不能用不同意见覆盖。第三个请求重放首次内容，返回已有记录。因此 HTTP 成功两次，最终轨迹中只有一次 `REVIEWED`。

## 这条意见如何变成测试题

复核人确认的是“差额仍待查明”，无需把整份工单发到评测服务。可以抽出一个脱敏条件“双方各一条，账户 5 000 分，业务 4 500 分”，要求回答保留 500 分差额、引用金额条款、不能声称已补偿。原始备注、任务号和真实账号都用不上。这里的 REC-102 本来就是公开合成样本，收进预留回归题后可以捕获退化，不能再当作新鲜盲测数据。

延伸阅读 · [FastAPI 接口测试](https://fastapi.tiangolo.com/zh/tutorial/testing/) · [回顾工作台的数据流](./desk)

**Java 与 Python 联调及工作台 · 24 / 32** · [本篇目录](../catalog#capstone) · [运行与复现](../reference#capstone) · [下载示例工程](/workshop.zip)
