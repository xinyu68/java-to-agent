# SQLAlchemy 与 SQLite

进程内的列表随重启丢失。先把文档写进关系数据库，再将数据库接到 Web 请求中。这里用 SQLite，从第一个例子开始就能在本机验证 SQL，不用先装数据库服务。

## 各对象分别活多久

| 对象 | 职责 | 常见生命周期 |
|---|---|---|
| Engine | 持有数据库配置和连接池 | 应用进程 |
| Session | 跟踪实体和本次工作单元 | 单次业务操作或请求 |
| ORM 实体 | 描述表中的一条记录 | 读取或写入期间 |
| Pydantic 模型 | 定义接口输入输出 | 请求或响应阶段 |

<<< @/../examples/web/f13_orm.py [web/f13_orm.py]

```text
生成编号 1
['接口规范']
```

这个独立脚本没有 HTTP 请求。可以把第一行理解为插入后取回数据库分配的主键，第二行来自新会话发出的查询。把数据库操作简化成 SQL，可以看到它们之间还隔着一次提交。

```sql
INSERT INTO documents (title) VALUES ('接口规范');
COMMIT;
SELECT id, title FROM documents WHERE title LIKE '%接口%';
```

这里略去了建表、事务起点和转义细节。程序使用 SQLAlchemy 绑定参数，实际开发中不要把搜索词拼进 SQL。

## 看懂一次插入和查询

`Mapped[int]` 声明 ORM 映射，`mapped_column(primary_key=True)` 标记主键。`Base.metadata.create_all` 能创建缺失的表，已存在表的列变更应使用迁移工具。这里的内存库只存在于示例进程，最后一章换成本地数据库文件。

`session.add` 把实体放入待写集合。`flush` 将 INSERT 发给数据库，常用于在提交前拿到生成的 ID。离开 `session.begin()` 时，正常退出就提交，异常退出就回滚。第二个 Session 重新读数据，证明第一次工作单元成功完成。

`select` 返回表达式对象。`scalars` 在这个查询中直接给出 Document 实例。`contains(..., autoescape=True)` 把用户输入里的百分号、下划线按普通字符处理，避免关键词被误当 SQL LIKE 通配符。

::: details 自测 · 拿到编号 1 后、离开事务块前抛异常，第二个会话会查到这篇文档吗？
异常离开事务块会触发回滚。假设外层捕获了异常并继续执行查询，结果是空列表。若异常没有被捕获，程序会提前结束，连第二行都不会打印。
:::

## 一页两本书，为什么查了三次

加一个一对多关系。第 1 本书有章节 11、12，第 2 本为空，第 3 本留给下一页。外键 `book_id` 记录归属，`relationship` 提供 `book.parts` 属性。它们分工不同，能够访问属性并不代表子表数据已经在内存里。

<<< @/../examples/web/f13_relations.py#models [web/f13_relations.py]

每页最多两本，第一页 `after=0`，下一页传上一页最后一本的 id。先对父记录作有序分页，再读取各自的章节。

<<< @/../examples/web/f13_relations.py#page [web/f13_relations.py]

右键运行 `web/f13_relations.py`。每轮新建 Session，避免上一轮已经加载的对象影响计数。最后一列由 `before_cursor_execute` 事件统计实际执行的 SELECT。

```text
False [(1, [11, 12]), (2, [])] 3
True  [(1, [11, 12]), (2, [])] 2
```

默认延迟加载先查一页，再分别为 1 和 2 查子表，空集合也要查。这就是本例的 N+1。[selectinload](https://docs.sqlalchemy.org/en/20/orm/queryguide/relationships.html#select-in-loading) 将本页键合并成类似 `WHERE book_id IN (1, 2)` 的查询。父记录很多时可能分批执行，不能把“两条”当成任意规模的保证。

::: details 改成 join 后直接 LIMIT 2，会漏掉谁？
若按父、子编号升序展开两表，前两行都是第 1 本书的章节，去重后只剩一本。普通内连接还会丢掉没有章节的第 2 本。若要返回完整的父记录页，可以沿用上面的两步加载。脚本也验证 `after=2` 时只得到 `[(3, [])]`。若按时间排序且存在同一时间的记录，排序和游标都应加唯一编号作为第二个条件。
:::

## 自己动手

在 PyCharm 的 `f13_orm.py` 里给 `create_engine` 加上 `echo=True`，对照 SQL 日志找到 INSERT、COMMIT 和 SELECT，观察生成编号的打印位置。

同一事务中再插入“接口测试”。按 ID 倒序只取第一条，检查输出。

::: details 展开参考解法与验收结果
提交前执行 `session.add(Document(title="接口测试"))`。给查询追加 `.order_by(Document.id.desc()).limit(1)`。结果应为 `['接口测试']`。把 `echo=True` 加到 `create_engine` 可以看到 SQL 和参数。
:::

延伸阅读 · [SQLAlchemy 2.0 ORM 入门](https://docs.sqlalchemy.org/en/20/orm/quickstart.html)
