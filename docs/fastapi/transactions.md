# 事务边界与连接管理

一次导入两篇同名文档，第二篇触发唯一约束。业务希望整批失败，数据库中一条也不留下。这个例子用两次写入被同一个事务保护来验证。

## 让依赖管理会话，业务决定提交时间

<<< @/../examples/web/f14_transactions.py [web/f14_transactions.py]

客户端发给 `POST /batch` 的是一个 JSON 数组。第一次传 `["A","A"]`，得到 409 和 `{"detail":"标题冲突"}`。第二次传 `["A","B"]`，得到 200 和 `{"count":2}`。控制台只打印一个 `2`，它来自最后的数据库计数查询。

这两个 2 的含义不同。响应里的 `count` 来自本次提交的列表长度，最后查询得到的是全表行数。数据库预先有其他记录时，两者就会分开。

`get_session` 通过 `yield` 把本次 Session 交给路由，离开作用域后统一关闭。`with session.begin()` 则明确规定哪几步必须一起成功。写入过程中即使已经执行过 `flush`，回滚仍能撤销本次未提交的写入。

## 手工推演两次提交

| 时刻 | 事务内发生了什么 | 这次请求结束后还剩几条 |
|---|---|---|
| 第一次，插入 A | 第一个 INSERT 已经执行，尚未提交 | 仍处于事务中 |
| 第一次，再插入 A | 唯一约束冲突，异常离开 `session.begin()` | 0，返回 409 |
| 第二次，依次插入 A 和 B | 两次 INSERT 成功，离开事务块时提交 | 2，返回 200 |

在第一个断言后、第二个断言前，临时加入下面这两行。它们和两个断言保持相同缩进，用新会话检查第一次回滚的效果。

```python
with Session(engine) as check:
    assert check.scalar(text("SELECT count(*) FROM docs")) == 0
```

在 Java 中常把 `@Transactional` 放到服务方法上。这里用 `with` 的缩进范围明确划定原子操作。如果把 `with session.begin()` 挪到 `for` 循环内部，第一条 A 就单独提交了。再运行，新增的断言会立即暴露部分写入。

还要留意 SQLAlchemy 的自动开启事务行为。若在同一 Session 上先做一次普通查询，再进入 `session.begin()`，可能遇到 `A transaction is already begun on this Session`。需要一起保证一致性的查询和写入应放在同一个事务块里。

## 为什么要在事务块外处理冲突

约束冲突可能在提交时才出现。把 `try` 放在 `with` 外，异常先穿过事务管理器触发回滚，再转换成 409。若手动管理 `commit`，失败后需要先 `rollback` 才能继续复用 Session。本实验只有一种预期的完整性冲突，正式系统应检查具体约束。

## SQLite 和多线程的特别之处

内存数据库通常随连接存在。测试客户端可能在另一线程执行同步路由，本例用 `StaticPool` 和 `check_same_thread=False` 让测试共享同一内存连接。它适合这里的串行实验。真实服务中不要让并发请求共享一个 Session，也应避免在打开数据库事务时等待大模型长时间生成。

::: details 自测 · 若初始已有 C，两次请求仍按原顺序执行，第二个响应和最终行数各是多少？
第一批失败时只回滚自己的事务，原来的 C 保留。第二批新增 A、B，响应为 `{"count":2}`，最终表里有 3 行。
:::

## 是数据库锁住了，还是应用借不到连接

右键运行 `web/f14_pool.py`。这个实验只建一个文件型 SQLite 数据库，池中只有一条常驻连接，不允许临时扩容。外层事务插入了 7，尚未提交，就在同一个调用栈里又借一次。

<<< @/../examples/web/f14_pool.py#pool [web/f14_pool.py]

```text
timeout 0
after rollback 0
```

第二次借用等了约 50 毫秒才失败，连 SQL 都没机会发出。异常穿过 `engine.begin()`，第一条连接回滚并归还，才到 `except`，所以第一个 0 表示此刻池中借出数。第二个 0 用新事务重新查表，证明未提交的行没留下。把异常捕获放进外层事务内部并吞掉，外层就可能正常提交。

::: details 明明设了 10 条连接，为什么不代表能同时服务 10 位用户？
用户数、请求数和事务数不同。一次请求可先后开启多个事务，等待模型时若一直占用连接，实际可用数会很少。观察池借用等待、事务时长和数据库锁等待，先确定堵在哪里。有限 [QueuePool](https://docs.sqlalchemy.org/en/20/core/pooling.html) 的每个进程上限是 `pool_size + max_overflow`，还要乘进程和副本数量。

隔离级别解决另一个问题。两个事务分别读到剩余配额 1，都决定扣减，单靠“有事务”不能排除重复成功。可用 `UPDATE quota SET n=n-1 WHERE id=:id AND n>0`，检查影响行数，再在目标数据库实际隔离级别下做并发测试。上面的单连接实验无法验证两个并发事务的可见性。
:::

接着用 [异步 ORM](./async-orm) 检查并发任务的会话边界，再到 [数据库迁移](./migrations) 处理已有表结构的演进。

## 自己动手

在 PyCharm 运行 `f14_transactions.py`，先加上文中的中间断言，确认第一批结束后确实为零。再做下一步，分别核对响应和表中行数。

把第二次请求改为 `["A","A"]`，同步修改断言。再尝试在事务里拿掉第二次插入，解释前后状态。

::: details 展开参考解法与验收结果
两次都冲突时，最终行数应是 0。若只提交一次 `["A"]` 就会成功，最终行数为 1。原示例中第二次能插入 A，正好证明第一次失败没有残留半批数据。
:::

延伸阅读 · [SQLAlchemy 事务](https://docs.sqlalchemy.org/en/20/orm/session_transaction.html) · [yield 依赖](https://fastapi.tiangolo.com/zh/tutorial/dependencies/dependencies-with-yield/)
