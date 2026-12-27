# 业务规则文档与版本体系设计

一张工单在 3 月 1 日使用 15 分钟宽限期。3 月 2 日改为 10 分钟。复盘这张工单时，直接取最新版本会发生什么？

假设唯一可见的事实是 10:00 扣减成功，查询 10:12 时业务侧成功返回空记录。按旧规则还剩 3 分钟，按新规则已经超出 2 分钟。如果复盘和当时的结果相反，先检查喂给模型的规则版本。

## 规则要有可以查询的边界

本项目的样本覆盖三种容易混淆的情况。日期区间左闭右开，`end` 当天已经不适用，`None` 表示没有约定结束日。

| 租户 | 引用编号 | `start` | `end` | 宽限期 |
|---|---|---|---|---:|
| demo-a | R02-v1 | 2026-01-01 | 2026-03-02 | 15 分钟 |
| demo-a | R02-v2 | 2026-03-02 | 无 | 10 分钟 |
| demo-b | R02-v1 | 2026-01-01 | 无 | 30 分钟 |

`R02` 是相对稳定的业务编号，`R02-v1` 指向具体版本。两个租户甚至可以有相同的版本号，因此“命中了 R02-v1”还不够。校验必须包含租户。

另有一个时间维度容易混淆。教学库用 `day` 选择规则日期，用 `at` 回放同一天内的流水。切换 `day` 会把同一组模拟流水套用到另一个规则日期，便于做对照实验。真实的跨日复盘需要完整时间戳、时区和对应日的历史流水。

<ReconcileLab kind="rules" />

## 保持程序约束与解释材料一致

系统有八种内置规则。每个状态只在自己的候选规则范围内解释。

| 编号 | 触发条件 | 需要讲清的问题 |
|---|---|---|
| R01 | `matched` | 两侧各一笔且金额对齐 |
| R02 | `wait`、`missing` | 根据适用的宽限期决定等待或复核 |
| R03 | `amount` | 差额的方向和证据 |
| R04 | `duplicate` | 同号重放与不同流水的差别 |
| R05 | `unknown` | 查询超时，缺少业务证据 |
| R06 | `business_only` | 业务存在，账户查空 |
| R07 | 退款边界 | 负数流水不属于当前导入契约 |
| R08 | 证据回放 | 回放只能使用当时可见的数据 |

`not_found` 没有订单证据，不会去模型端猜原因。R07 和 R08 用于查阅，当前没有对应的自动对账状态。

`rules.py` 中的 `WINDOWS` 同时提供数值配置和 R02 说明文字。代码用整数分钟判断，文档随配置生成。把“15”写在程序里，又让同事独立维护一份包含数字的提示词，会增加两者不一致的风险。

## 生效日和失效日归哪一版

这四次查询只比较租户和日期。开始日可以取到，结束日已经不在范围里。

```python [effective.py]
windows = [
    ("demo-a", "R02-v1", "2026-01-01", "2026-03-02", 15),
    ("demo-a", "R02-v2", "2026-03-02", None, 10),
    ("demo-b", "R02-v1", "2026-01-01", None, 30),
]

def find(owner, day):
    return [(key, delay) for tenant, key, start, end, delay in windows
            if tenant == owner and start <= day and (end is None or day < end)]

for tenant, day in [("demo-a", "2026-03-01"), ("demo-a", "2026-03-02"),
                    ("demo-b", "2026-03-02"), ("demo-a", "2025-12-31")]:
    print(find(tenant, day))
```

```text
[('R02-v1', 15)]
[('R02-v2', 10)]
[('R02-v1', 30)]
[]
```

最后一行返回空列表很重要。不要在没有有效配置时沿用今天的宽限期。完整实现的 `grace` 此时拒绝计算，调用方需要补充规则或转交人员处理。

<<< @/../examples/reconcile/rules.py#filter [reconcile/rules.py]

`catalog` 取指定租户的内置版本和自建版本。`_day` 校验日期格式和日历合法性。`active` 将失效和未来版本挡在切块之前。`by_code` 用于得到某个业务编号的确定版本，供后文核对召回结果。

## 一条扩展规则包含哪些字段

下面是工作台 `POST /api/rules` 的请求示例，和内置规则使用不同编号。

```json [扩展文档请求体]
{
  "id": "R20-v1",
  "title": "补充凭证",
  "text": "人工复核时附上回执编号，无法查到时说明缺少的来源。",
  "start": "2026-01-01",
  "end": "2026-03-02"
}
```

首次写入返回 `{"id":"R20-v1"}`。再提交同一版本会收到 422。扩展编号为 R09 到 R99，版本从正整数开始，标题最多 80 字，正文最多 2000 字。新增版本必须与旧版本的有效期错开。未填失效日的版本会一直占用后续区间，教学实现只允许追加，所以示例给首版设定了结束日。

新增文档可以参与搜索。要让它改变执行条件，还必须独立定义可信配置、状态映射和回归测试。任意上传一篇文字不能改写预置的 R02。

::: details 为什么不先搜索所有规则，最后删除不允许的引用？
其他租户的词项可能参与统计，未来版本也可能占满前三名。即使最终没有显示它们，排在后面的正确规则已经丢失。应先确定可见集合，再切块、计算相关性和构造模型上下文。
:::

## 旧版已经失效，新版明天才生效

下面用同一个临时库先制造一次重叠，再让两份条款间隔一天。`dict(v2, start=...)` 只复制并替换第二版的开始日，失败的写入没有生效。

```python [version_test.py]
from pathlib import Path
from tempfile import TemporaryDirectory
from reconcile import rules

v1 = dict(id="R20-v1", title="补充凭证", text="记录回执编号。",
          start="2026-01-01", end="2026-03-02")
v2 = dict(id="R20-v2", title="补充凭证", text="记录回执编号和来源。",
          start="2026-03-01")

with TemporaryDirectory() as folder:
    db = Path(folder) / "versions.db"
    rules.put_rule(db, v1)
    try:
        rules.put_rule(db, v2)
    except ValueError as error:
        print(error)
    else:
        raise AssertionError("未拦截版本重叠")
    rules.put_rule(db, dict(v2, start="2026-03-03"))
    for day in ["2026-03-01", "2026-03-02", "2026-03-03"]:
        doc = rules.by_code("R20", day=day, db=db)
        print(day, doc["id"] if doc else None)
```

```text
相同规则的版本有效期不得重叠
2026-03-01 R20-v1
2026-03-02 None
2026-03-03 R20-v2
```

3 月 2 日没有可引用的 R20。用旧版兜底会引用已经失效的条款，借用明天的版本则会倒填未来信息。这里没有要求所有日期都有规则，能否容许空档是另一项发布约束。

如果 v2 从 3 月 2 日开始，两份条款正好交接。这和上面的 3 月 3 日生效只差一个日期，却会改变一整天的报告。判断区间重叠时，两边的起点都要严格早于另一个区间的终点。

延伸阅读 · [Python 的 date.fromisoformat](https://docs.python.org/zh-cn/3.12/library/datetime.html#datetime.date.fromisoformat)

**构建业务规则知识库 · 09 / 32** · [本篇目录](../catalog#capstone) · [运行与复现](../reference#capstone) · [下载示例工程](/workshop.zip)
