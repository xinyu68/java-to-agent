<script setup>
import ProductionLab from '../.vitepress/theme/ProductionLab.vue'
</script>

# 任务状态机与持久化

调查 J1 在第一次执行时进入 RUNNING。随后它暂停，等人工审批，审批通过又回到了 RUNNING。恰好这时，第一次执行留下的“任务已完成”请求迟到了。如果数据库只检查 `status = 'RUNNING'`，它会接受这次旧提交吗？

## 让旧请求和新执行碰一次面

依次点击“提交任务 → 领取任务 → 申请审批 → 审批通过 → 重放旧请求”。留意第一次和第二次进入 RUNNING 时的版本号。再试一遍直接完成只读报告，或在排队时取消。

<ProductionLab mode="task" />

只生成报告时，任务可以成功结束，报告本身仍然可以写“建议人工复核”。如果需求进一步要求创建工单，才需要把真实审批纳入任务生命周期。这里用扩展场景演示如何等待审批，批准后恢复的是原来的 J1。

## 先写允许的迁移，再设计表

| 当前状态 | 允许的后继状态 | 触发者举例 |
|---|---|---|
| QUEUED | RUNNING、CANCELLED | 执行者领取，或调用者取消 |
| RUNNING | WAITING_APPROVAL、SUCCEEDED、FAILED、CANCELLED | 执行者提交进度、结束或确认停止 |
| WAITING_APPROVAL | RUNNING、CANCELLED | 获授权的审批结果触发恢复或停止 |
| SUCCEEDED、FAILED、CANCELLED | 本例不再迁移 | 终态只读，重新调查用新任务 |

具体项目还可以设置 CANCEL_REQUESTED、RETRY_WAIT 等中间状态。每增加一个状态，需要确定谁能进入、谁能退出、超时后怎么处理。等待人工期间只需要持久保存必要信息，无需让线程一直阻塞。

这里假设批准后还有处理步骤，任务会重新进入 RUNNING。[本篇综合项目](./workshop)把模拟回执与审批完成放在同一次数据库更新中，因此允许从 WAITING_APPROVAL 直接进入 SUCCEEDED。状态图要与实际剩余工作相符。

### 三列就能复现一次竞争

本章使用 SQLite 内存库执行真实的条件更新，按顺序模拟并发写入的先后。表里只保留任务号 id、状态 state 和每次变更都递增的 version。连接关闭后数据消失，便于反复运行。下一步会用文件库跨进程恢复。

本例的 version 是行修订号，与[第 4 章的发布版本](./versions)用途不同。综合项目的 version 表示策略版本，另用 attempt 标识不同轮次的执行资格，不能直接替换成这里的行修订号。

<<< @/../examples/production_labs/p06_state.py [production_labs/p06_state.py]

```text
RUNNING True
WAITING_APPROVAL True
RUNNING True
旧请求 False
新请求 True
('SUCCEEDED', 4)
```

## 把每次写入展开来看

| 动作 | 写入前 | 写入后 |
|---|---|---|
| 领取任务 | QUEUED v0 | RUNNING v1 |
| 请求审批 | RUNNING v1 | WAITING_APPROVAL v2 |
| 恢复执行 | WAITING_APPROVAL v2 | RUNNING v3 |
| 旧请求尝试完成 | 携带 v1，表中已是 v3 | 更新 0 行，仍为 RUNNING v3 |
| 新执行完成 | 携带 v3，表中也为 v3 | SUCCEEDED v4 |

NEXT 回答“从这个状态出发，目标状态合法吗”。SQL 条件回答“提交者原先看到的那一版现在还有效吗”。两者缺一不可。先 SELECT 再无条件 UPDATE 留下了竞争窗口，另一个执行者可能正好在两条语句之间改变这一行。

在 Java 项目中，可以把它理解为一次带版本号的条件更新。`rowcount == 1` 表示这条更新命中目标行。没有命中时，先在当前主体可见范围内重读任务。不要自动换成最新的 version 再强行提交，否则旧结果依然能覆盖新决策。

## 正式任务表还应记录哪些信息

- **身份与输入**。发起主体、操作类型、提交键、输入摘要和必要的请求参数。
- **执行进度**。状态、版本号、当前执行者、尝试次数、租约到期时间和任务截止时间。
- **恢复与审计**。已完成步骤的结果引用、失败原因、创建与更新时间，以及谁在何时批准了哪份证据。

业务表负责对外回答“这件事进展到哪一步、谁能操作”。LangGraph 检查点负责保存图的状态和继续执行所需的信息。两边可以共用一个业务关联号，但要明确哪个记录决定最终可见结果。写入跨两个存储时，还需要能找出并修复不一致的任务。

::: details 自测 · 改成 WHERE id=? AND state=?，旧请求就一定会失败吗？
不会。审批通过后状态重新变成 RUNNING，旧请求会命中这一行。保留单调递增的版本号才能看出它对应的是第一次执行。
:::

::: details 面试追问 · 更新结果为 0 行，一定是并发冲突吗？
还有可能是任务不存在、当前状态不匹配或权限条件未满足。对外返回的信息要遵守访问范围，内部日志再按权限记录诊断原因。这里的数据库只有一条教学记录。
:::

## 自己动手

打开 `production_labs/p06_state.py`，在 PyCharm 中运行。把最后两次完成操作换成“先取消，再收到迟到的成功请求”，检查是否能覆盖已取消状态。

::: details 展开参考解法与验收结果
保留 for 循环，在其后用下面三行替换最后三条 print，仍然放在连接上下文内。

```python
assert move(conn, "J1", "RUNNING", 3, "CANCELLED")
assert not move(conn, "J1", "RUNNING", 3, "SUCCEEDED")
assert show(conn) == ("CANCELLED", 4)
```

三个断言应全部通过。若主动调用 `move(conn, "J1", "CANCELLED", 4, "RUNNING")`，会在执行 SQL 前抛出“非法迁移”。这和携带过期版本返回 False 属于两类问题。
:::

**Agent 长任务与异步执行系统** · [本篇目录](../catalog#production) · [实验环境与复现](../reference#production)

延伸阅读 · [Python 3.12 SQLite 接口](https://docs.python.org/3.12/library/sqlite3.html) · [LangGraph 检查点](https://docs.langchain.com/oss/python/langgraph/persistence) · [第六篇的人工审批](../agent/approval)
