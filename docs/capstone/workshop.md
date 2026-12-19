# 完成一次端到端业务排查

设想今天你接手两笔异常订单。一笔在核对时只有账户流水，另一笔两侧都有记录，金额却差了 500 分。你要给同事一份能重放的调查记录，并说明哪些事实已经确定、哪些还需要人工核实。

这次只用合成数据，默认运行 Python 单机版。接过 Java 或 MCP 的读者可以用相同的输入再次联调，核对业务结果是否一致。先把推理写在纸上，再打开工作台验证。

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

在 PyCharm 打开解压后的 `document-workshop`，选择项目的 Python 3.12 解释器，按[环境配置](../basics/pycharm)安装依赖。右键运行 `main_reconcile.py`，打开[本机流水管理页](http://127.0.0.1:8022/#ledger)。窄屏下由左上角菜单切换页面。保留默认离线模式即可完成本章。

1. 选择工程内的 `reconcile/sample.csv`，点击 **导入 CSV**。全新工作区显示“新增 4 条，跳过重复 0 条”。
2. 再次选择同一个文件，保持内容不变并重新导入。应显示“新增 0 条，跳过重复 4 条”。
3. 选择 10:20，点击 **按时刻回放**，搜索 `REC-10`，检查四个流水号各出现一次。若导入过其它自编样本，改用完整订单号分别筛选。

服务端用租户和流水号识别重复。重复行的其他字段也必须相同，改了金额再导入会被视为冲突。重复运行过本章的工作区可能从第一次导入就报告 4 条重复。想从干净状态复现，直接运行本章结尾的临时库练习，无需删除已有数据。

## 第二步，回放一笔会改变结论的订单

在 **异常订单** 页搜索 `REC-101`，筛选条件切到 **全部订单**。分别选择 10:10、10:18 和 10:19，每次点击 **按时刻回放** 后观察状态。

默认筛选只显示需要复核的订单，已对齐和等待中的记录会从列表消失。切换到全部订单再核对，避免把“筛选后没有显示”误判成“没有流水”。

选回 10:18，点击该行的 **智能排查**。确认表单仍是 10:18，策略为 Agent 调查，故障模拟为正常运行。填写“请先列出证据并解释为什么没有到账”，点击 **开始排查**。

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

保存任务编号。将排查时刻改为 10:19，再发起一次调查。此时报告应包含 BZ-101，状态为 `matched`。进入 **系统监控** 搜索 REC-101，两次任务编号不同，旧报告的证据仍只有 TX-101。工作台保留历史复核任务。若要关闭旧任务，可在复核意见中说明后续查到的凭证编号与新任务编号。

::: details 反例 · 如果把 10:18 的业务侧查空改成超时
保持订单号和时刻不变，选择“业务查询超时”。任务依旧需要复核，但状态应为 `unknown`，适用规则为 R05-v1，业务金额与差额均为 `null`。这时不能把 2400 分当成已确定的缺口。排查结束后记得把模拟故障切回正常运行。
:::

## 第三步，追踪 500 分的差额

选择 REC-102，排查时刻改为 10:20，使用 Agent 调查和正常运行。可以直接在智能排查页填入“请说明金额差额，并给出两侧流水证据”。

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

1. 点击 **去复核**，核对任务编号、订单号、排查时刻和差额。暂时不要提交意见。
2. 在 PyCharm 停止 `main_reconcile.py`，再运行同一个入口。重新加载[本机人工复核页](http://127.0.0.1:8022/#review)，按刚才的任务编号定位 REC-102。
3. 填写“TX-102 与 BZ-102 差额 500 分，等待业务方核实关联关系”，点击 **提交意见并恢复任务**。
4. 在 **系统监控** 搜索刚才的完整任务编号。点击 **查看详情**，检查最后一次事件和复核意见，再点击 **导出报告**。

浏览器会下载 JSON 文件。把文件拖到 PyCharm 打开，重点核对下面几个字段。示例省略了运行时生成的编号、耗时等字段。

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

::: details 自测 · 首次提交成功，但浏览器没有收到响应。可以更换意见再试一次吗？
先按任务编号读取记录。如果已保存，核对现有意见。使用同一编号和同一意见重放会返回原记录，换成另一条意见则会被拒绝，避免覆盖先前结论。若要追加说明，应单独设计可追踪的补充记录。
:::

## PyCharm 动手 · 把这次演练变成自动验收

在工程根目录新建 `check_workshop.py`，和 `main_reconcile.py` 放在同一层。用临时目录创建数据库，再用 `TestClient` 直接调用 FastAPI 应用。无需事先启动服务器。目标是验证重复导入、时间回放、重建应用后恢复、重复提交和最终报告。

::: details 参考解法
```python
from pathlib import Path
from tempfile import TemporaryDirectory
from fastapi.testclient import TestClient
from reconcile.app import create_app

content = (Path(__file__).parent / "reconcile" / "sample.csv").read_bytes()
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
        for _ in range(2):
            response = client.post(task + "/resume", json={"note": "差额 500 分，等待核查"})
            response.raise_for_status()
        saved = client.get(task + "/export").json()
        print(saved["status"], saved["state"], saved["trace"].count("REVIEWED"))
        assert saved["evidence"] == ["TX-102", "BZ-102"]
```

两个 `TestClient` 分别使用新建的应用实例，共享同一个临时数据库路径。这个测试能证明恢复依赖持久化记录，实际进程重启仍按前面的工作台步骤验证。

```text [预期输出]
{'inserted': 4, 'duplicates': 0}
{'inserted': 0, 'duplicates': 4}
10:18 missing ['TX-101']
10:19 matched ['TX-101', 'BZ-101']
amount REVIEWED 1
```

最后一行的 1 表示重复提交相同意见后，执行轨迹仅有一次 REVIEWED。相同的请求可以到达两次，复核结果只能生效一次。
:::

最后再给自己加一道题。把第二次复核意见换成不同内容，预测状态码，确认导出文件仍保留第一条意见。可对照工程内 `tests/test_reconcile_api.py` 的 `test_ndjson_and_persistence`，查看断言覆盖了哪些失败路径。

延伸阅读 · [FastAPI 接口测试](https://fastapi.tiangolo.com/zh/tutorial/testing/) · [回顾工作台的数据流](./desk)

**Java 与 Python 联调及工作台 · 24 / 32** · [本篇目录](../catalog#capstone) · [运行与复现](../reference#capstone) · [下载示例工程](/workshop.zip)
