# 构建异常查询与排查接口

同事从异常列表点进 REC-017，列表写着等待，详情却已经对齐。两边都能查到数据，怎样判断哪里出了差错？

先看请求。列表携带了 `at=10:05`，详情没有传时间，服务使用默认值 10:20。这 15 分钟内，业务流水刚好出现了。两个结果各自成立，放在一起却会误导使用者。

## 约定一次查询的语义

工作台为教学身份 `demo-a` 提供三个入口。时间均按同一个模拟业务日解释。`at` 是观察数据的时点，浏览器当前时间不参与计算。

| 请求 | 用途 | 成功结果 |
|---|---|---|
| `POST /api/import` | 上传 UTF-8 CSV，表单文件字段名 `file` | 写入数和重复数 |
| `GET /api/batch?at=10:05` | 按订单号排序，返回每单一份结果 | 数组，可再按 `status` 筛选 |
| `GET /api/rows?order_id=REC-017&at=10:05` | 查看该时点的流水证据 | 数组，没有可见流水时为 `[]` |

批量查询只覆盖当时至少有一条可见记录的订单。双侧都没出现的订单不会凭空出现在结果里。`status` 省略会列出全部状态，包含正常对齐的订单。

## 先分组求结果，再筛选分页

初学者容易先分页取流水，再把这页交给对账程序。假设页面只剩一个空位，恰好把同一订单的两条流水拆到相邻两页，第一页就可能出现假的单边账。

本例先按租户和时间取出可见记录。`rows(db, None, at, tenant)` 中的 `None` 表示不限制订单号。`defaultdict(list)` 在第一次访问某个订单号时自动放入空列表，随后追加流水。

<<< @/../examples/reconcile/ledger.py#batch [reconcile/ledger.py]

`compare` 的输入是一个订单的完整证据，输出有状态和金额。每个订单计算完才交给接口层。给定一次固定数据快照，下面的代码先过滤 `status`，再按 `offset` 跳过指定条数并取 `limit` 条。

<<< @/../examples/reconcile/app.py#query [reconcile/app.py]

`Query(0, ge=0)` 约束偏移量必须非负，`limit` 的范围是 1 到 1000。`status` 这里保留为字符串，输错成 `amont` 会得到空列表。团队如果希望拼写错误立即返回 422，可以将它收紧成状态枚举。修改时要一起确认客户端是否仍发送空字符串。

## 不启动服务也能验证完整请求

在 PyCharm 打开配套工程，在 `main_reconcile.py` 旁创建 `check_query.py`。`create_app` 会给临时数据库装入合成数据，`TestClient` 在当前进程中执行真实的路由、校验与数据访问，不需要配置模型。

```python [check_query.py]
from pathlib import Path
from tempfile import TemporaryDirectory
from fastapi.testclient import TestClient
from reconcile.app import create_app

with TemporaryDirectory() as folder:
    with TestClient(create_app(Path(folder) / "query.db")) as client:
        for at in ["10:05", "10:20"]:
            page = client.get("/api/batch", params={"at": at, "limit": 1})
            page.raise_for_status()
            first = page.json()[0]
            params = {"at": at, "order_id": first["order_id"]}
            details = client.get("/api/rows", params=params)
            details.raise_for_status()
            evidence = [row["tx_id"] for row in details.json()]
            print(at, first["order_id"], first["status"], evidence)
            assert first["proof"] == evidence
        print(client.get("/api/batch?limit=0").status_code)
        print(client.get("/api/rows?at=9:00").status_code)
```

```text
10:05 REC-017 wait ['TX-10086']
10:20 REC-017 matched ['TX-10086', 'BZ-017']
422
422
```

两个 422 经过的路径不同。`limit=0` 被 FastAPI 参数校验拒绝，请求未进入处理函数。字符串 `9:00` 到达流水读取层后，由 `minute` 抛出 `ValueError`，应用统一映射为 422。客户端处理 `detail` 时需要兼容校验错误列表和单条错误消息。

::: details 断点排查 · 第一次看见两条记录时从哪里查起？
先在详情路由检查 `at` 和 `order_id`。两者都对，再去 `ledger.rows` 看 SQL 的时间条件究竟是 `visible` 还是 `occurred`。若数据库返回一条，界面却有两条，检查状态缓存与列表选中项。没必要先修改模型提示词。
:::

## 用工作台重放一遍

在 PyCharm 运行 `main_reconcile.py`，等服务启动后打开 [本机 API 文档](http://127.0.0.1:8022/docs)。展开 `GET /api/batch`，点 **Try it out**，填入 `at=10:20`、`status=amount`、`limit=1`，执行后核对第一条记录。初始样本的关键字段如下。

```json [响应第一项节选]
{
  "order_id": "REC-018",
  "status": "amount",
  "account_cents": 10000,
  "business_cents": 9000,
  "diff_cents": 1000,
  "proof": ["TX-018", "BZ-018"]
}
```

页面显示的是本机工作台数据。导入过其他样本时，条目与顺序可能改变。需要稳定复现时用上面的临时库实验。

## PyCharm 练习 · 写一个能识别分页顺序的测试

在 `check_query.py` 的客户端代码块内补一条请求。只看 `matched`，跳过第一单，取下一单。再确认查询另一个租户的 REC-099 拿不到明细。

::: details 参考解法与验收
```python
params = {"at": "10:20", "status": "matched", "offset": 1, "limit": 1}
page = client.get("/api/batch", params=params)
assert [r["order_id"] for r in page.json()] == ["REC-022"]
other = client.get("/api/rows", params={"order_id": "REC-099", "at": "10:20"})
assert other.status_code == 200 and other.json() == []
```

初始快照中 `matched` 的两个订单是 REC-017 和 REC-022。先分页再过滤会拿到 REC-018，过滤后为空，该断言就能揭露错误。
:::

::: details 自测 · limit=1 能让数据库只处理一条订单吗？
当前实现仍会加载当前租户所有可见流水，逐单计算后才切片。优点是容易检查每笔订单完整性，代价是内存和计算量随流水数增长。数据量变大时，可在固定批次上生成带快照号的订单级结果，为状态和订单号建索引，按快照翻页，点详情时沿用同一快照。新增数据另开批次，避免翻页过程中发生漂移。
:::

延伸阅读 · [FastAPI 查询参数](https://fastapi.tiangolo.com/zh/tutorial/query-params/) · [请求文件](https://fastapi.tiangolo.com/zh/tutorial/request-files/) · [接口测试](https://fastapi.tiangolo.com/zh/tutorial/testing/)

**实现对账业务核心 · 08 / 32** · [本篇目录](../catalog#capstone) · [运行与复现](../reference#capstone) · [下载示例工程](/workshop.zip)
