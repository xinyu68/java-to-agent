# 从零搭建第一个可运行版本

这一章只需要一个空 Python 文件。先把输入压缩到最简单的情况，已知扣减发生于 10:00，业务端可能查空、返回匹配的凭证，或根本没有可靠响应。暂不处理金额和重复，留到[对账引擎](./match)。

## 第一版只做决策

在 PyCharm 里新建 `first_case.py`，解释器选择 Python 3.12。将下面代码手写一遍，右键运行该文件。

```python
def decide(now: int, business: list[str] | None, grace: int = 15):
    if business is None:
        return "unknown", None
    if business:
        return "matched", None
    cutoff = 10 * 60 + grace
    if now < cutoff:
        return "wait", f"{cutoff // 60:02d}:{cutoff % 60:02d}"
    return "missing", None

for now, rows in [(605, []), (605, None), (612, ["BZ-017"]), (615, [])]:
    print(decide(now, rows))
```

```text
('wait', '10:15')
('unknown', None)
('matched', None)
('missing', None)
```

`list[str] | None` 表示正常返回凭证列表，或者无可靠结果。`if not business` 会把两者合并。先处理 `is None`，才有资格解释一个空列表。`605` 表示当天第 605 分钟，换算成 10:05。余数用 `02d` 补零。

## 把两行数据接进来

在同一文件的末尾加一个小型数据源。把查询时刻作为参数传入，测试就不必依赖电脑当前时间。

```python
def business_at(now: int) -> list[str]:
    row = {"id": "BZ-017", "occurred": 601, "visible": 612}
    return [row["id"]] if row["visible"] <= now else []

assert decide(611, business_at(611)) == ("wait", "10:15")
assert decide(612, business_at(612)) == ("matched", None)
print("时间边界通过")
```

把 `visible` 临时改成 `occurred`。第一条断言应该失败。点 PyCharm 行号旁的空白处加断点，选择 Debug，观察 `business_at(611)` 的返回值为什么已经有了凭证。修正后保留这两条断言。

## 在完整工程里找同一个判断

[下载工程](/workshop.zip)，打开 `document-workshop` 根目录。不要分别打开其下某个包，否则同级模块可能找不到。首次运行先按[PyCharm 环境配置](../basics/pycharm)安装依赖。

| 从哪里进入 | 找到刚才的哪个概念 | 看什么 |
|---|---|---|
| `reconcile/ledger.py` | `rows`、`compare` | SQL 可见条件与超时优先级 |
| `reconcile/rules.py` | `grace` | 同一天不同租户的宽限期 |
| `reconcile/agent.py` | `investigate` | 一次调用产生一个独立任务 |
| `verify_reconcile.py` | 端到端断言 | 临时库、复核恢复、MCP 和评测 |
| `main_reconcile.py` | 服务入口 | 本地保存的任务可在重启后查看 |

只想跑业务判断时，右键运行 `checkpoints_reconcile.py`。它在临时目录执行分阶段示例，不修改工作台数据。随后运行 `verify_reconcile.py` 对照完整结果。只需要操作界面时运行 `main_reconcile.py`，不需要同时开两个服务。

::: details 自测 · 第一版有哪两种会误判的输入
`["A", "B"]` 会被当成匹配，另一侧金额不符的单笔记录也会通过。因为函数只知道列表是否为空。补充流水号、金额与业务唯一性约束后，才能分出重复与差额。
:::

## PyCharm 动手 · 缩短宽限期

规则明天改为 10 分钟。今天 10:10 还应该等，明天相同条件已经到复查时刻。不要修改函数默认值，显式传入两个窗口。

::: details 参考答案
```python
assert decide(610, [], grace=15) == ("wait", "10:15")
assert decide(610, [], grace=10) == ("missing", None)
assert decide(610, None, grace=10) == ("unknown", None)
```

完成后尝试把扣减时刻也变成参数，加入 09:58 扣减、10:13 复查的跨小时样本。整数分钟相加就能处理这个边界。跨日、跨时区要改用带日期和时区的时间值。
:::

**从业务需求到项目架构 · 04 / 32** · [本篇目录](../catalog#capstone) · [运行与复现](../reference#capstone) · [下载示例工程](/workshop.zip)
