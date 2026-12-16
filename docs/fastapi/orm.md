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

## 自己动手

在 PyCharm 的 `f13_orm.py` 里给 `create_engine` 加上 `echo=True`，对照 SQL 日志找到 INSERT、COMMIT 和 SELECT，观察生成编号的打印位置。

同一事务中再插入“接口测试”。按 ID 倒序只取第一条，检查输出。

::: details 展开参考解法与验收结果
提交前执行 `session.add(Document(title="接口测试"))`。给查询追加 `.order_by(Document.id.desc()).limit(1)`。结果应为 `['接口测试']`。把 `echo=True` 加到 `create_engine` 可以看到 SQL 和参数。
:::

延伸阅读 · [SQLAlchemy 2.0 ORM 入门](https://docs.sqlalchemy.org/en/20/orm/quickstart.html)
