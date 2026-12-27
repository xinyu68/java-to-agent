# 只读权限、租户范围和执行上限

模型给出了一条查询，只做读取，没有修改。它能不能读到别家店的退款？**只读解决写入问题，看谁的数据要靠另一层约束。** 查询还可能运行很久，或只返回一部分看起来很完整的结果。

## 三种错误分别在哪里停止

| 请求或故障 | 第一个能拦住它的位置 | 用户看到什么 |
|---|---|---|
| 候选多带 `tenant="B"` | 候选结构校验 | 范围未获允许，尚未开库 |
| 查询本来会产生两行，后台仅允许一行 | 多取一行后统一检查 | 超过上限，不产生总计 |
| 实验把时间预算设为 0 | SQLite 进度回调 | 查询超时，未出报告 |
| SQL 忘写租户过滤 | 独立只读文件，或 PostgreSQL 行级策略 | 当前角色读不到 B |

第一层和最后一层要同时有。权限从服务端身份推导，客户端不能改数据库地址，也不能指定用哪个数据库角色。下面两个实验只使用合成数据。

## 默认实验 · 只读取服务端选定的文件

<<< @/../examples/data_agent/query.py#guard [data_agent/query.py · SQLite 读取边界]

先看 `read`。`db` 是应用准备的临时文件，`mode=ro` 以只读方式打开。`authorize` 是 SQLite 准备语句时询问的授权函数，它只允许教学模板所需的查询、数据表和聚合函数。外层还有固定查询结构。这里的授权函数没有逐行检查租户，SQLite 的数据范围由分店铺建文件来隔离。

`set_progress_handler` 每执行若干条虚拟机指令检查一次预算。回调返回非零时中断。使用单调时钟计算已过时间，系统时间调整不会把预算拉回去。这个回调不等同于完整的网络或锁等待超时，服务入口还要单独控制排队和整个请求的时限。

```text [verify_data_agent.py 中三次独立的负例]
['rejected'] 指标、时间或范围未获允许
['validated', 'stop'] 结果超过行数上限，不能拿截断数据计算
['validated', 'stop'] 查询超时，未出报告
```

超时题用 0 毫秒主动触发中断，说明失败分支能工作，不能用来估算数据库吞吐。授权与进度回调分别见 [Python sqlite3 连接文档](https://docs.python.org/zh-cn/3.12/library/sqlite3.html#sqlite3.Connection.set_authorizer) 和 [进度处理函数](https://docs.python.org/zh-cn/3.12/library/sqlite3.html#sqlite3.Connection.set_progress_handler)。

## 隔离实验 · 同一实例里放两家店

PostgreSQL 可以让不同角色在同一张表中看到不同的行，通常称为行级安全策略或 RLS。本例先以建库身份导入全部样本，再给报告角色 `report_a` 赋 SELECT 权限和两条行策略。该角色不能登录，测试在受控事务中切换到它。

::: details 临时 PostgreSQL 里的建表与权限
<<< @/../examples/verify_data_pg.py#role [verify_data_pg.py · setup]
:::

```sql
BEGIN READ ONLY;
SET LOCAL ROLE report_a;
SET LOCAL statement_timeout = '2s';
SELECT DISTINCT tenant FROM paid_order;
SELECT oid FROM paid_order WHERE tenant = 'B';
ROLLBACK;
```

在本地临时库，第一条查询只返回 A，第二条返回零行。脚本还核对了退款表，避免只过滤主表。报表角色与表所有者不同，原因在于 PostgreSQL 中表所有者通常能绕过行策略，超级用户和拥有 BYPASSRLS 属性的角色也有特殊权限。详见 [PostgreSQL 行级安全说明](https://www.postgresql.org/docs/current/ddl-rowsecurity.html)。

这里在一个受控实验中切换角色是为了核验策略。真实应用应使用权限受限的连接池身份，不能把教学用的建库身份交给查询端。

**生成与约束查询 · 07 / 12** · [本篇目录](../catalog#data) · [运行与复现](../reference#data) · [下载示例工程](/workshop.zip)
