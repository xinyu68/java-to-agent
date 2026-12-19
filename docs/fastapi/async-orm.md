# SQLAlchemy 异步数据库与连接池

同时到达三个请求，连接池里只有两条连接。第三个请求会收到 500、等一会儿，还是挤进别人的事务？要回答这个问题，先分清 **协程、会话、物理连接** 各自活多久。

上一章的[同步事务](./transactions)已经能保证一批文档一起提交。这里保持相同的业务约束，改成异步读写。全程使用三组教学输入，先在本页推演，再运行脚本验证。

## 三个请求，两把钥匙

每个任务拿一个独立的 `AsyncSession`。会话刚创建时通常还没有借连接。第一次执行 SQL 时，驱动从池里借出一条连接，所在事务提交、回滚或会话关闭后才归还。任务在等待网络时会让出 Python 的执行机会，它借走的连接仍可能留在手里。

| 时刻 | 请求 A | 请求 B | 请求 C | 借出数 |
|---|---|---|---|---:|
| 创建三个会话 | 准备查询 | 准备查询 | 准备查询 | 0 |
| 第一波查询 | 已借出 | 已借出 | 等待空位 | 2 |
| A 结束 | 已归还 | 读取中 | 拿到空位 | 2 |
| 全部退出 | 完成 | 完成 | 完成 | 0 |

这是一次可能的调度。A、B、C 哪两个先拿到连接由运行情况决定。下面的实验只检查峰值与最终归还情况。

熟悉 MyBatis 的读者可把引擎和连接池类比为进程内共享的 `DataSource`。`AsyncSession` 还负责本次工作中的对象状态和事务。不要把它放在全局变量里给三个并发任务共用。

## 先看实际使用的四个对象

| 对象 | 创建时机 | 关闭或释放 |
|---|---|---|
| `AsyncEngine` | 应用启动时一次 | 关闭时 `await engine.dispose()` |
| `async_sessionmaker` | 绑定引擎时一次 | 复用工厂，每个任务单独调用 |
| `AsyncSession` | 一次请求或一个并发分支 | 离开 `async with sessions()` |
| 事务 | 一组需要一致的操作开始时 | 正常提交，异常回滚 |

下面的模块没有 Web 框架依赖。`target` 是文件路径时走 `aiosqlite`，传入独立实验库的 `postgresql+psycopg` 地址时走 Psycopg。两者使用相同的查询方法。SQLite 文件版方便练习 API，锁和并发写入行为要在目标数据库再验证。

<<< @/../examples/extension/storage.py [extension/storage.py]

`pool_size=2`、`max_overflow=0` 表示这个引擎最多借出两条连接。`pool_timeout=2` 限定**等空闲连接**的时间，单位是秒。已经交给数据库的查询耗时由其他超时机制控制。池按需建立连接，不会因为写了 2 就在启动时执行两次登录。

`expire_on_commit=False` 让提交后已经加载的普通字段仍可读取。它不能保证字段一直新鲜，也不会提前加载关联对象。异步代码访问未预取的关系字段可能触发额外 I/O。需要关联对象时，可按照 [ORM 查询](./orm) 的方式在查询中明确选择要加载的关系。

## 一批标题究竟写入了几条

第一批传 `["A", "A"]`，两行属于同一个租户。唯一约束由数据库判断。`flush()` 把变更发往数据库，此时可能已经分配 ID。第二行冲突，异常穿过事务上下文，第一行也会回滚。随后在同一会话开始一笔新事务，写入 `["A", "B"]` 成功。

`flush` 成功到 `commit` 完成之间仍可能失败，所以业务函数在事务块外才返回结果。不要根据“编号跳过了一个数字”推断有一条数据没回滚。PostgreSQL 序列可能消耗了编号，验证应该看行和约束。

## PyCharm 实验，观察连接的借还

打开配套工程根目录，选择 Python 3.12 项目解释器并安装根目录依赖。右键 `try_async_orm.py` → **Run**。这次用临时文件库，建表由[下一章的迁移](./migrations)完成。无需启动接口、数据库服务或下载模型。

<<< @/../examples/try_async_orm.py [try_async_orm.py]

`checkout` 在连接借出时计数，`checkin` 在归还时计数。额外的 `Event` 是一扇实验闸门。第一个查询先等着，第二个借到连接时打开闸门，让我们稳定地观察到两个并发使用者。实际路由里不要加这道闸门。

```text
同租户重名，整批回滚
读取 ['A', 'B', 'A'] 峰值 2 仍占用 0
```

结果按创建任务的顺序读取，即使 B 更早完成，打印列表的第二项仍然是 B。三个任务都放到一个会话里会破坏独立事务的前提。即使某次碰巧串行执行，结果也无法验证池的排队行为。

## 为什么连接用光了，CPU 却很空闲

假设一个请求查完数据库后还要等待模型生成 15 秒。把等待放在事务内部，两个慢请求就能占满这个教学池。下面两段只移动等待的位置。设 `sessions` 由上面的工厂创建，`summarize` 是一个异步函数。

```python
# 反例。查询打开的事务在等待模型期间仍持有连接。
async with sessions() as session:
    row = await find_document(session, "lab", 1)
    if row is not None:
        result = await summarize(row.title)

# 拆开边界。读取需要的普通字段后先退出会话。
async with sessions() as session:
    row = await find_document(session, "lab", 1)
    title = row.title if row is not None else None

if title is not None:
    result = await summarize(title)
```

若摘要最终要写回，输入记录可能已经变更。保存时再开短事务，按版本号校验并决定重算或放弃，别用一笔长事务横跨模型调用。对慢速 SSE 响应，还要核对 [yield 依赖何时退出](./depends)。

| 现场 | 第一项检查 |
|---|---|
| `QueuePool limit ... reached` | 记录借出数、等待时长和事务耗时，找谁在等待外部系统 |
| `MissingGreenlet` | 检查模型转响应时是否意外触发了延迟查询 |
| `ProactorEventLoop` 错误 | Windows 的 Psycopg 异步连接需要兼容的事件循环，见下面的入口 |
| 测试有时出现跨事件循环异常 | 在同一应用生命周期内创建和释放引擎，避免多个事件循环复用已打开的连接 |

## 换成 PostgreSQL

Windows x64 上可以在同一解释器补装 `production/requirements.txt`。在 PyCharm 右键 `verify_extension_pg.py`，它创建临时 PostgreSQL 实例和独立数据目录，在关闭时清理。这里的缓存仍是本地替身。安装包不可用时，保留 SQLite 路线或走[容器工程版](../reference#extension)。

脚本在 Windows 的 Python 3.12 进程中先选择 `WindowsSelectorEventLoopPolicy`，再启动异步实验和 TestClient。这个处理只作用于运行该入口的进程。更高版本 Python 的事件循环策略有变化，迁移时应按驱动文档复核。

## 自己动手

把任务数从 3 改为 6，查询顺序改为 A、B、A、B、B、A。运行前先写出期望标题、峰值和最终占用。再算一算，四个独立 Worker 都使用这个池配置，应用最多可能同时借出几条连接？

::: details 查看推演与参考修改
将任务列表中的输入改为 `(ids[0], ids[1], ids[0], ids[1], ids[1], ids[0])`，同时把结果断言改成 `["A", "B", "A", "B", "B", "A"]`。峰值仍为 2，结束后为 0。每个进程一个引擎时，四个进程最多借出 8 条。预算还要为迁移、运维和其他实例留余量。

如果改成单连接池，原来的双人闸门也要改掉。否则第一个请求在等第二个借到连接，第二个却在等第一个归还。这恰好演示了如何在没有高 CPU 的情况下把自己卡住。
:::

延伸阅读 · [SQLAlchemy 2.0 异步会话](https://docs.sqlalchemy.org/en/20/orm/extensions/asyncio.html) · [连接池](https://docs.sqlalchemy.org/en/20/core/pooling.html) · [Psycopg 异步注意事项](https://www.psycopg.org/psycopg3/docs/advanced/async.html)
