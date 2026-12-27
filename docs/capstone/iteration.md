# 使用 AI Coding 完成一次需求迭代

值班同事想把“需要人工核对”的订单单独列出来。现有的 `status=amount` 只返回金额不符的单，重复扣减和缺单也要复核。这次变更从一个容易误判的例子开始。金额差为 0，能直接排除吗？

## 两条差额相同的记录

| 10:20 初始数据 | 账户侧 | 业务侧 | 差额 | 需复核 |
|---|---:|---:|---:|---|
| REC-017 | 一笔 10 000 分 | 一笔 10 000 分 | 0 | 否，正常对齐 |
| REC-019 | 两笔各 5 000 分 | 一笔 10 000 分 | 0 | 是，扣减出现两次 |
| REC-023 | 一笔 5 600 分 | 暂时查空 | 5 600 | 否，仍在宽限期 |

因此用 `bool(diff_cents)` 会同时犯两种错。它漏掉 REC-019，又把 REC-023 提前送给了人工。核对引擎已经输出 `review`，接口只需引用这个判断。这里查的是当前时刻需要关注的订单。它与“某个调查任务是否已提交意见”是两回事。

## 一份可交给编程助手的任务说明

```text [变更记录]
范围限于 GET /api/batch 和对应回归测试。
新增布尔参数 review_only，省略或传 false 都与原接口相同。
true 只保留 review 为真的订单，和已有 status 筛选取交集。
保留已授权范围和原有顺序，筛选完成后再按 offset 和 limit 切片。
不改流水、核对引擎、复核意见和已有断言。
交付记录包含一次旧版失败、一组反例和回退后的结果。
```

任务说明没有列出具体返回的订单号。验收时用原来七笔种子数据逐行核对，其中包括上表中两笔差额为零的单。

## 从一次返回 200 的失败开始

旧版没有声明 `review_only`。发送 `GET /api/batch?at=10:20&review_only=true` 时，它忽略了未知参数，返回全部 7 笔，HTTP 状态依然是 200。仅检查“接口能打开”看不到这个错误。

```text [相同输入，只列订单尾号]
原始接口       017 018 019 020 021 022 023
按非零差额筛选     018     020 021     023
按 review 筛选     018 019 020 021
```

以下是配套工程实际使用的查询代码。新参数默认关闭，布尔转换由 FastAPI 在入口处理。`status` 和 `review_only` 都在切片之前作用于每笔订单的完整核对结果。

<<< @/../examples/reconcile/app.py#query [reconcile/app.py]

### 为什么不能先取一页

假设每页一条。拿原数组第一条再过滤，只会得到空页，因为 REC-017 无需复核。先缩小到四条再分页，第一页是 REC-018，第二页才是 REC-019。原来按 `status=amount` 筛选也有这个问题。导入 `sample.csv` 后，符合金额差异的 REC-018 和 REC-102 应分别在第一、二页。

```python
from pathlib import Path
from tempfile import TemporaryDirectory
from fastapi.testclient import TestClient
from reconcile.app import create_app

with TemporaryDirectory() as folder, TestClient(create_app(Path(folder) / "batch.db")) as api:
    def query(**params):
        response = api.get("/api/batch", params={"at": "10:20", **params})
        return response.raise_for_status().json()

    print(len(query()), query() == query(review_only=False))
    print([r["order_id"] for r in query(review_only=True)])
    print(query(review_only=True, offset=1, limit=1)[0]["order_id"])
    print(query(status="matched", review_only=True))
    print(api.get("/api/batch?review_only=maybe").status_code)
```

```text
7 True
['REC-018', 'REC-019', 'REC-020', 'REC-021']
REC-019
[]
422
```

`query() == query(review_only=False)` 只比较两个新版本调用。要证明兼容，还需要改动之前留下的七条完整响应。本次另外在临时目录比对了旧输出和新结果，包括字段值与顺序。

| 接口版本 | 不带新参数 | 指定 true | 每页一条时的第二页 |
|---|---|---:|---|
| 变更前 | 7 笔 | 7 笔，忽略条件 | REC-018 |
| 加入筛选 | 与旧响应逐项相同 | 4 笔 | REC-019 |
| 在隔离副本回退 | 与旧响应逐项相同 | 7 笔 | REC-018 |
| 重新应用 | 与旧响应逐项相同 | 4 笔 | REC-019 |

退回老版本时，依赖新参数的调用方会悄悄得到未筛选数据。兼容老客户端和支持新功能是两个验收标准。工作台已有的前端筛选仍保留，接口扩展不要求页面同时升级。

## 把审查结论留给下一个人

记录原始错误、最小反例、改动位置和仍有的限制。当前实现每次读出可见流水，按订单分组后再筛选，适合小型课堂数据。若扩大到百万行，分页不会自动减少分组的成本。可把已核对状态做成带批次号的投影，再按租户、批次、状态、订单号建立查询路径。

::: details 用 SQL 下推筛选时能先过滤业务侧流水吗
不能。订单状态来自两侧共同核对。先把没匹配的业务行删掉会改变原本的分差。可以下推可信的租户与时间条件，再基于核对结果过滤状态。用老版本测试和一组反例检查优化前后是否语义等价。
:::

**项目交付与独立开发验收 · 30 / 32** · [本篇目录](../catalog#capstone) · [运行与复现](../reference#capstone) · [下载示例工程](/workshop.zip)
