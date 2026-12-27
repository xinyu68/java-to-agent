# Alembic 数据库版本管理

新版本给文档增加 `category` 分类。新机器上第一次启动没问题，升级旧机器后却报 `no such column: lab_documents.category`。为什么同一份代码，一个库能运行，另一个库连查询都失败？

`Base.metadata.create_all()` 可以为缺失的表建表，已有表的结构不会随 Python 类自动演进。对存量数据，必须回答三件事。旧行如何补值？数据库改到了哪一步？新版应用出问题时如何安全退回？

## 从一行数据看两个版本

| 步骤 | 栏目 | 旧记录 | 版本表 |
|---|---|---|---|
| 初次建表 | id、tenant、title | 插入 green 的《旧手册》 | docs_01 |
| 向前升级 | 多一列 category | 旧手册 / general | docs_02 |
| 退回旧版 | 去掉 category | 旧手册 | docs_01 |
| 再次升级 | 恢复列定义 | 旧手册 / general | docs_02 |

把 Alembic 类比为 Java 服务使用的 Flyway 或 Liquibase。每次变更都有版本标识和前一个版本，工具根据数据库当前版本计算需要运行的变更。版本由脚本里的 `revision`、`down_revision` 建立关联，文件名只为读者提供线索。

## 从第一版开始，保留历史

本书使用 Alembic 1.20.1。版本脚本里的 `op` 提供修改数据库结构的操作，`sa` 是 SQLAlchemy 的简写。`upgrade` 描述向前一步怎样变更，`downgrade` 描述怎样撤回这一步。下面两份文件都交由迁移工具调用，不能只运行其中的一个函数来推断当前版本。

<<< @/../examples/extension/migrations/versions/v1_documents.py [extension/migrations/versions/v1_documents.py]

这段脚本把旧表定义固定在历史中。直接导入今天的 `Document` 类来创建旧表会产生隐患。类已经包含分类，重建第一版时就多了一列，第二版再加同名列便失败。

`downgrade()` 会删除整张表。下面的实验只退到第一版，绝不对有价值的数据运行这个删表动作。

## 第二版怎样照顾已经存在的数据

<<< @/../examples/extension/migrations/versions/v2_category.py [extension/migrations/versions/v2_category.py]

先用 SQL 读一遍升级意图，细节由方言生成。

```sql
ALTER TABLE lab_documents
ADD COLUMN category VARCHAR(32) DEFAULT 'general' NOT NULL;
```

- `nullable=False` 要求每行都能读到非空分类。
- `server_default` 把缺省值写进数据库定义。老服务插入时没提供该列，数据库仍会补值。Python 侧的 `default` 无法覆盖别的程序直接执行的 SQL。
- `batch_alter_table` 让 Alembic 在需要时通过批量重建表处理 SQLite 的结构变更。大表要评估额外磁盘、复制时间和锁影响。

“未分类”可以接受时才可以统一填 `general`。假如新增字段是付款币种，历史数据不能靠猜。先允许空值，按可信来源回填，再检查无法匹配的行，最后添加约束。

## 一次升级、回退与再次升级

配套工程中，PyCharm 的入口是 `try_migrations.py`。它在临时目录里建库，通过 `extension.storage.database` 创建引擎，通过 `extension.schema.migrate` 找到上面两份脚本。第一次只插入第一版已有的列。`conn.run_sync` 让需要同步连接的检查逻辑使用当前连接，`mappings().one()` 则表示本例应当只查到一行，并按列名取值。

<<< @/../examples/try_migrations.py [try_migrations.py]

```text
docs_02 旧手册 general
docs_01 旧手册 无分类列
docs_02 旧手册 general
```

脚本核对三种证据。`alembic_version` 显示当前版本，`inspect` 查看数据库实际列名，再读取原有行。单看命令没有报错，无法发现误删历史行或把值填错的问题。

## 从异步应用进入迁移环境

上面调用的 `migrate` 只有两个方向。默认升级到最新节点 `head`，指定 `rollback=True` 时降级到给出的版本。程序根据当前文件定位迁移目录，所以改变 PyCharm 工作目录也无需编辑数据库路径。

<<< @/../examples/extension/schema.py [extension/schema.py]

`conn.run_sync` 让 Alembic 使用同一条连接的同步接口。在事件循环里直接再调用 `asyncio.run` 会引起嵌套事件循环错误。这个桥接方法只用于 SQLAlchemy 同步风格的数据库逻辑，耗时的 CPU 运算仍会阻塞当前线程。

::: details 迁移脚本怎样找到连接
<<< @/../examples/extension/migrations/env.py [extension/migrations/env.py]

`Config.attributes` 传递连接对象，`env.py` 负责配置当前迁移上下文，版本脚本只处理表和数据。这里特意使用程序入口，不需要另行创建 `alembic.ini`。常规项目使用自动生成草稿时，应在环境中提供目标元数据并人工复核脚本。
:::

## 新增字段、改列名与回滚不是同一件事

假设第二版有一位同事把《旧手册》改到 `legal`。降级会删除这列，再升级只会按默认值生成 `general`。数据行还在，但原来的分类已经丢失。

| 场景 | 先做什么 |
|---|---|
| 新程序故障，旧程序还可以读写带新列的表 | 回退应用，先保留兼容的新列 |
| 旧程序仍在写入 | 先做兼容变更，再回填，切流后验证读写，最后清理旧列 |
| 自动生成脚本把改名识别为删列加列 | 检查迁移草稿，使用明确的重命名或复制验证方案 |
| 多个 Worker 同时启动 | 由单独的发布步骤按顺序迁移，应用只检查所需版本 |
| 两个分支各自新增了版本 | 先检查两个父节点和兼容性，再决定合并顺序 |

本例的单进程服务为方便练习，在 `lifespan` 内升级临时库。迁移前应核对目标、可恢复备份和预计锁表时间。不同数据库对 DDL 事务的支持存在差异，即使有外层事务，也要验证中途失败后的实际结构。

## 回到同一个版本号，原来的分类还在吗

上面的第一条记录恰好使用默认分类，容易让人误以为降级再升级可以恢复一切。下面换一条明确写入 `legal` 的记录。

| 版本经过 | 只读标题的旧查询 | 读取分类 |
| --- | --- | --- |
| 初次处于 `docs_02`，自定义分类 | 旧手册 | legal |
| 降到 `docs_01` | 旧手册 | 结构里已经没有这一列 |
| 再升到 `docs_02` | 旧手册 | general |

旧查询三次都能读到“旧手册”。最后一格由新列的数据库默认值生成。版本号恢复只能证明已经执行到某一步，无法找回被删列中的原值。需要保留自定义分类时，应优先考虑只回退应用，或在变更前保留能按租户、主键恢复的备份。

::: details 回归用例 · 从一条自定义分类观察降级结果

这是下载工程中的 pytest 用例，复用上述迁移脚本。`tmp_path` 由测试框架提供独立目录，`asyncio.run` 只在普通测试函数里启动一次事件循环。测试会读取降级后的标题和重新升级后的分类。

<<< @/../examples/tests/test_migration_history.py [tests/test_migration_history.py]

```text
1 passed
```
:::

下一步用[缓存](./cache)减少重复读取，再把角色、租户和缓存放到[同一个接口实验](./oauth)里。

延伸阅读 · [Alembic 迁移操作](https://alembic.sqlalchemy.org/en/latest/ops.html) · [共享连接与异步引擎](https://alembic.sqlalchemy.org/en/latest/cookbook.html)
