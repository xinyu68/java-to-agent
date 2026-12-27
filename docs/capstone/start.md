# 从零搭建第一个可运行版本

这一章的两个完整例子都可以单独读，运行时只需要 Python 3.12。先把输入压缩到最简单的情况，已知扣减发生于 10:00，业务端可能查空、返回匹配的凭证，或根本没有可靠响应。暂不处理金额和重复，留到[对账引擎](./match)。

## 第一版只做决策

`business` 只可能是两类值。`None` 表示请求没有拿到可信结果，列表表示查询已完成，其中 `[]` 表示没有查到。每次返回两个值，前者是状态，后者是建议的复查时刻。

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

## 扣减从 10:00 提前到 09:58 会怎样

第二版把扣减分钟也作为参数。`divmod` 一次返回整除结果和余数，正好对应小时和分钟。示例另给了一条 10:12 才出现的记录，最后两次调用展示只改可见性的结果。

```python [window.py]
def decide(occurred, at, business, grace=15):
    if business is None:
        return "unknown", None
    if business:
        return "matched", None
    deadline = occurred + grace
    if at >= deadline:
        return "missing", None
    hour, minute = divmod(deadline, 60)
    return "wait", f"{hour:02d}:{minute:02d}"

debit = 9 * 60 + 58
print(decide(debit, 612, []))
print(decide(debit, 613, []))
print(decide(debit, 613, None))
for grace in (15, 10):
    print(decide(600, 610, [], grace))
events = [("BZ-017", 612)]
for now in (611, 612):
    ids = [key for key, visible in events if visible <= now]
    print(decide(600, now, ids))
```

```text
('wait', '10:13')
('missing', None)
('unknown', None)
('wait', '10:15')
('missing', None)
('wait', '10:15')
('matched', None)
```

- 前三行把 09:58 加 15 分钟得到 10:13。10:12 成功查空还等，10:13 成功查空转缺单，10:13 超时仍未知。
- 第四、五行同在 10:10 查一笔 10:00 的扣减。窗口从 15 分钟变成 10 分钟，同一个输入就跨到了截止时刻。
- 最后两行回到 15 分钟窗口。10:12 业务凭证出现后，无需等到 10:15。

这里限定在同一天。跨过午夜后，仅靠时分无法判断 00:02 究竟在 23:59 的前面还是后面，[数据模型](./model)会给出带日期的对照。

## 在完整工程里找同一个判断

[配套工程](/workshop.zip)把上面几个决定放在不同模块。下面这张表也能用来从网页直接定位源码。

| 从哪里进入 | 找到刚才的哪个概念 | 看什么 |
|---|---|---|
| `reconcile/ledger.py` | `rows`、`compare` | SQL 可见条件与超时优先级 |
| `reconcile/rules.py` | `grace` | 同一天不同租户的宽限期 |
| `reconcile/agent.py` | `investigate` | 一次调用产生一个独立任务 |
| `verify_reconcile.py` | 端到端断言 | 临时库、复核恢复、MCP 和评测 |
| `main_reconcile.py` | 服务入口 | 本地保存的任务可在重启后查看 |

::: details 可选 · PyCharm 中的三个入口
[环境配置](../basics/pycharm)使用打开后的 `document-workshop` 根目录。`checkpoints_reconcile.py` 按顺序显示八个阶段的结果。`verify_reconcile.py` 在临时库核对调查、复核、MCP 和评测。`main_reconcile.py` 启动保存本机数据的工作台。三个入口用途不同，可以分别运行。
:::

::: details 第一版有哪两种会误判的输入
`["A", "B"]` 会被当成匹配，另一侧金额不符的单笔记录也会通过。因为函数只知道列表是否为空。补充流水号、金额与业务唯一性约束后，才能分出重复与差额。
:::

**从业务需求到项目架构 · 04 / 32** · [本篇目录](../catalog#capstone) · [运行与复现](../reference#capstone) · [下载示例工程](/workshop.zip)
