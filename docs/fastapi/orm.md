# SQLAlchemy 与 SQLite

进程内的列表随重启丢失。先把文档写进关系数据库，再将数据库接到 Web 请求中。这里用 SQLite，从第一个例子开始就能在本机验证 SQL，不用先装数据库服务。

这里有两个容易混淆的名字。SQLite 是实际保存记录的数据库，可以保存在内存中，也可以保存在文件中。SQLAlchemy 是 Python 操作数据库的库，本篇使用 2.0.59。它提供对象关系映射（ORM），让我们用类表示表、用实例表示行。前半页用临时内存库讲清一次读写，进程结束后数据也会消失。

## 各对象分别活多久

| 对象 | 职责 | 常见生命周期 |
|---|---|---|
| Engine | 持有数据库配置和连接池 | 应用进程 |
| Session | 跟踪实体和本次工作单元 | 单次业务操作或请求 |
| ORM 实体 | 描述表中的一条记录 | 读取或写入期间 |
| Pydantic 模型 | 定义接口输入输出 | 请求或响应阶段 |

下面只有一张表。`DeclarativeBase` 提供映射的公共基础，`Document.__tablename__` 规定表名。`id: Mapped[int]` 表示编号对应一个整数列，`mapped_column(primary_key=True)` 进一步指定这是主键。`String(80)` 声明了列类型，SQLite 本身不会按这里的 80 自动拒绝超长字符串。

读写时出现的两个 `with` 也要分开看。`Session(engine)` 提供一次操作要用的会话，`session.begin()` 则把里面的写入放在同一个事务中。逗号表示依次进入两个上下文，退出时先结束事务，再关会话。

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

::: details 拿到编号 1 后、离开事务块前抛异常，第二个会话会查到这篇文档吗？
异常离开事务块会触发回滚。假设外层捕获了异常并继续执行查询，结果是空列表。若异常没有被捕获，程序会提前结束，连第二行都不会打印。
:::

## 两条都匹配，怎样只拿最后插入的一条

下面给“接口规范”和“接口测试”分别分配编号 1 和 2。`desc()` 让编号从大到小排序，`limit(1)` 只取第一行。在这个按顺序分配编号的例子里，两者一起使用才能得到最后插入的一条。真实的“最近更新”通常要按更新时间排序，再用编号区分相同时间。

```python
from sqlalchemy import create_engine, select
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column


class Base(DeclarativeBase):
    pass


class Document(Base):
    __tablename__ = "documents"
    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str]


engine = create_engine("sqlite://")
Base.metadata.create_all(engine)
with Session(engine) as session, session.begin():
    session.add_all([Document(title="接口规范"), Document(title="接口测试")])

with Session(engine) as session:
    query = select(Document.title).where(Document.title.contains("接口", autoescape=True))
    print(list(session.scalars(query.order_by(Document.id))))
    print(list(session.scalars(query.order_by(Document.id.desc()).limit(1))))
engine.dispose()
```

```text
['接口规范', '接口测试']
['接口测试']
```

这次 `select` 只选了标题列，所以 `scalars` 直接交出字符串。`order_by` 会返回新的语句对象，第二次查询不会继承第一次的升序条件。

## 一页两本书，为什么查了三次

加一个一对多关系。第 1 本书有章节 11、12，第 2 本为空，第 3 本留给下一页。外键 `book_id` 记录归属，`relationship` 提供 `book.parts` 属性。它们分工不同，能够访问属性并不代表子表数据已经在内存里。

如果先读书，再通过 `book.parts` 取章节，SQLAlchemy 默认可能到访问属性时才查询子表，这叫延迟加载。另一种方法是查询父记录时加 `selectinload(Book.parts)`，预先把这一页所需的子记录一起取回。

配套程序用 `after=0` 表示从开头取两本，下一页传上一页最后一本的编号。每轮新建 Session，避免已加载的对象干扰计数。第一列是是否预加载，中间是书和章节编号，最后一列由 `before_cursor_execute` 事件监听器统计实际执行的 SELECT 数。

<<< @/../examples/web/f13_relations.py [web/f13_relations.py]

```text
False [(1, [11, 12]), (2, [])] 3
True [(1, [11, 12]), (2, [])] 2
```

默认延迟加载先查一页，再分别为 1 和 2 查子表，空集合也要查。这就是本例的 N+1。[selectinload](https://docs.sqlalchemy.org/en/20/orm/queryguide/relationships.html#select-in-loading) 将本页键合并成类似 `WHERE book_id IN (1, 2)` 的查询。父记录很多时可能分批执行，不能把“两条”当成任意规模的保证。

::: details 改成 join 后直接 LIMIT 2，会漏掉谁？
若按父、子编号升序展开两表，前两行都是第 1 本书的章节，去重后只剩一本。普通内连接还会丢掉没有章节的第 2 本。若要返回完整的父记录页，可以沿用上面的两步加载。脚本也验证 `after=2` 时只得到 `[(3, [])]`。若按时间排序且存在同一时间的记录，排序和游标都应加唯一编号作为第二个条件。
:::

下一章用[两次同名写入](./transactions)观察事务回滚，以及把提交位置移到循环里面会留下什么。

延伸阅读 · [SQLAlchemy 2.0 ORM 入门](https://docs.sqlalchemy.org/en/20/orm/quickstart.html)
