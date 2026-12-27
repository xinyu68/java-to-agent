# AI 编程的能力边界与常见错误

“改动已经完成，所有测试通过，分页不会漏数据。”这句话包含三项独立判断。你可以看到代码差异，可以核对运行过哪些测试，还要检查这些测试是否真的覆盖了“漏数据”的条件。

下面这份实现第一页排得对，每页两条也能完整翻到末尾。每页只取一条时，第二页恰好跳过了 02。

## 代码看起来对，为什么还是少一条

假设已经按用户隔离，下面三条任务都属于 Alice。显示顺序按 `created` 倒序，同一时刻按 `id` 倒序。用户将每页条数从 2 改成 1，第一次应得到 03，下一次应得到同一时刻的 02。

这个独立示例只用 Python 3.12 标准语法。代码用 `(创建时间, 编号)` 元组表示行，游标直接使用上一页最后一行。实际网络接口还需要把传入的游标解析成当前用户可见的锚点。

```python [audit_cursor.py]
rows = [(100, "01"), (200, "02"), (200, "03")]

def candidate(items, limit, cursor=None):
    ordered = sorted(items, reverse=True)
    if cursor is not None:
        ordered = [row for row in ordered if row[0] < cursor[0]]
    return ordered[:limit]

first = candidate(rows, 1)
second = candidate(rows, 1, first[-1])
print(first)
print(second)
```

```text
[(200, '03')]
[(100, '01')]
```

第一条记录的时间是 200。候选代码要求 `created < 200`，恰好把同样在 200 创建的 02 一起过滤了。问题来自查询中的两个比较条件不一致。排序使用了时间和编号，程序也拿到了完整游标，但过滤时只读了时间。

| 改法 | 第二页第一条 | 原因 |
|---|---|---|
| `row[0] < cursor[0]` | 01 | 漏掉同一时刻的另一行 |
| `row[0] <= cursor[0]` | 03 | 把锚点又取了一遍 |
| `row < cursor` | 02 | 先比较时间，相同再比较编号，排除锚点 |

这里采用双降序、固定宽度编号，两列都非空。可以用 Python 元组的字典序比较。对于升降方向混合或存在空值的排序，必须重新推导边界条件。

```sql [双降序时下一页的位置条件，参数由应用绑定]
SELECT id, created, status
FROM investigation_jobs
WHERE owner = :owner
  AND (created < :ts OR (created = :ts AND id < :id))
ORDER BY created DESC, id DESC
LIMIT :page_size;
```

`:ts` 和 `:id` 来自同一条已验证归属的锚点。若只依据客户端传入的时间或身份拼查询，排序修好了仍可能留下别的错误。第十四章会继续讨论[实际数据库查询](./sql)。

## 五种常见的错误信号

| 智能体的提议或结论 | 你要索取的证据 | 先做的动作 |
|---|---|---|
| “项目里已有 `list_by_owner` 可以复用” | 定义、参数、调用处 | 查找符号，找不到就标成建议新增 |
| “和第十篇的 `GET /tasks` 一样” | 路由注解和 HTTP 方法 | 第十篇只有 POST 集合与 GET 单条等操作，核对路径和版本 |
| “把小于改成小于等于就好了” | 连续三页的任务号 | 检查锚点重复和相同时刻遗漏 |
| “同时升级 ORM 并替换登录方案” | 当前依赖无法完成需求的最小复现 | 拆掉无关改动，保留原业务约束 |
| “CI 绿了，两个服务一定可以联调” | 任务名、运行版本、实际断言和执行日志 | 查看是否只跑了单侧替身测试 |

这些问题有的来自信息缺失，有的来自测试覆盖不足。仅仅再问一句“你确定吗”不会提供新的证据。更有效的办法是提供可区分两种实现的输入，并要求给出反例。

## 给助手一份可以被推翻的审查任务

```text [供对照的审查请求]
请只审查 audit_cursor.py，保留现有行为，先不改代码。
用每页 1 条和 2 条分别推演全部页面，列出每个游标和实际任务号。
用同一时刻的 03、02 检验结果是否重复或遗漏。
给出最小修复及其适用前提，不修改列表接口或依赖版本。
如果只做了推演，请明确哪些测试尚未执行。
```

手工推演可以反过来核实助手的报告。每页两条时，03 和 02 恰好落在第一页，下一页只剩 01，旧实现也能通过。改为每页一条，页边界落到相同创建时刻的两条记录中间，错误才会出现。

::: details 一页返回的条数正确，能否推出全量没有遗漏？
不能。这里第二页也确实返回了一条，只是返回了 01。除了每页条数，还要检查连续页面拼起来的任务号、顺序、唯一性和是否能结束。
:::

::: details 有唯一的排序次键，就能保证所有场景都没有漏行吗？
还要考虑排序字段是否会修改、数据会不会被删除或回填、用户是否需要固定快照。新增一条更近的任务通常不会挤进已有游标后面的结果，但延迟写入一条更旧记录可能改变后续页面。应先约定业务允许的可见性。
:::

## 同一批输入，为什么换个页大小就能发现错误

`fixed` 只控制一件事，比较完整元组还是只比较时间。`ids.extend` 把这一页的编号接到已经看到的编号后面。每页至少前进一行，最多读完三行再查一次空页，超过这个上限就说明可能重复取到某一页。

```python [walk_pages.py]
rows = [(100, "01"), (200, "02"), (200, "03")]

def walk(size, fixed):
    cursor = None
    ids = []
    for _ in range(len(rows) + 1):
        ordered = sorted(rows, reverse=True)
        if cursor is not None:
            if fixed:
                ordered = [r for r in ordered if r < cursor]
            else:
                ordered = [r for r in ordered if r[0] < cursor[0]]
        page = ordered[:size]
        if not page:
            return ids
        ids.extend(r[1] for r in page)
        cursor = page[-1]
    raise AssertionError("游标没有前进")

for size in (2, 1):
    print(size, walk(size, False), walk(size, True))
rows = [(200, "01"), (200, "02"), (200, "03")]
for size in (1, 2):
    print("同秒", size, walk(size, True))
```

```text
2 ['03', '02', '01'] ['03', '02', '01']
1 ['03', '01'] ['03', '02', '01']
同秒 1 ['03', '02', '01']
同秒 2 ['03', '02', '01']
```

前两行左侧是旧结果，右侧是修正结果。最后两行让三条都在同一秒创建，修正版改用两种页大小，结果仍完整且没有重复。每页两条时，时间为 200 的两行刚好在同一页，旧条件也能通过。每页一条时，两行被拆开，只有完整元组比较能找回 02。这是增加测试**区分能力**的一个例子。

**AI Coding 基础与底层原理** · [本篇目录](../catalog#coding) · [实验环境与复现](../reference#coding)

延伸阅读 · [PostgreSQL 的分页与排序](https://www.postgresql.org/docs/current/queries-limit.html) · [GitHub Copilot 的代码审查](https://docs.github.com/en/copilot/concepts/agents/code-review) · [如何描述开发任务](./task)
