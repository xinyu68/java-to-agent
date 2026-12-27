# 技术选型与架构设计

现在给你两个要求。其一，客服只想尽快知道下一步。其二，审计人员三天后要解释为什么当时作出了这个判断。只保存一段聊天记录，会在哪一步失去复现能力？

## 画出一笔请求的读写边界

```text [运行时组件与存储]
本机 Vue 工作台
  ├─ 批量核对 → FastAPI → ledger → SQLite 原始流水
  └─ 单单排查 → FastAPI → LangGraph
                           ├─ 账户查询 → 本地可见流水
                           ├─ 业务查询 → 本地 / Java / MCP 转 Java
                           ├─ 确定性核对 → 状态、分差、凭证集合
                           ├─ 规则选择 → 版本过滤 → 检索 → 核对编号
                           └─ 报告校验 → 完成或等待复核
任务投影 → reconcile.sqlite3      图检查点 → reconcile.sqlite3.graph.sqlite3
```

批量核对不触发模型。先筛出小部分可能需要解释的订单，再让使用者发起单笔调查。这样批量导入一千笔时，不会无意中产生一千次模型请求。

### 为什么有两份状态

工作台要按任务展示报告、意见和历史，图需要知道从哪个节点继续。两者读取目的不同。只保留图内部状态会让列表页依赖框架细节，只保留报告则无法恢复中断。

复核可能在图已完成、列表记录尚未更新时崩溃。恢复时先检查同一线程已写入的意见，再补齐投影。多进程部署还需要处理初次调查落库前的崩溃与孤立检查点，课堂版本没有实现跨库原子提交。

## 三个逐步可替换的决定

| 决定 | 当前选择 | 什么时候应该调整 |
|---|---|---|
| 谁判定金额与状态 | Python 纯函数，输入只包含已筛选记录 | Java 已有可信对账领域服务时，优先调用现有契约并做同题对照 |
| 谁决定调查动作 | 固定顺序或受限选择器，最多查询两侧一次 | 只有某些证据决定是否查下一项时，才值得扩展动作空间 |
| 数据放在哪里 | SQLite 保存课堂数据，pgvector 可选承担片段相似度查询 | 多副本写入、持续增量索引需要共享事务存储与独立索引版本 |

前几篇用过 Redis、多智能体和独立 Worker。这里一个人操作一套合成数据，直接把所有组件都装上，会掩盖决策本身。需要并发接管时，可以拿[第九篇的运行机制](../catalog#production)做第二版设计。

## 用契约替换依赖

当账户查询正常、业务查询超时时，应该保留哪一部分结果？把远端读取当作一个函数传进来。下面用两种实现演示相同输入怎样得到不同的事实。`Callable[[], list[str]]` 表示参数是一个不需要入参、正常时返回字符串列表的函数。`inspect(slow)` 先交给它函数本身，进入 `try` 后执行 `read()`。

```python
from collections.abc import Callable

def inspect(read: Callable[[], list[str]]) -> dict:
    try:
        records = read()
    except TimeoutError:
        return {"known": False, "ids": None}
    return {"known": True, "ids": records}

def slow():
    raise TimeoutError

print(inspect(lambda: []))
print(inspect(slow))
```

```text
{'known': True, 'ids': []}
{'known': False, 'ids': None}
```

在 Java 里，可以用一个接口和两个实现类做相同实验。Python 不必先写一个父类。只要签名和错误约定一致，测试就能注入失败函数。项目在 `agent.investigate` 中接收 `business`，由运行配置选择查询端。

::: details 模型返回「已对齐」时能直接更新状态吗
不能。模型只接触有限的事实，状态和引用必须与核对结果一致。模型不可用时，仍可按原有事实渲染受控模板。复核操作也不会修改原始流水。
:::

## 交给谁调用，决定谁能处理超时

`counted` 与 `counted()` 只有一对括号的区别。前者交出函数，后者先把函数运行完，再把返回值交出去。如果写成 `inspect(counted())`，发生超时时还没进入 `inspect`，它里面的 `except` 根本来不及接住。正常时也会出错，拿到的是列表，再执行 `read()` 就变成了调用一个列表。

下面的完整示例每次进入 `observe` 都重新建一个列表。内部函数可以访问外层的 `attempts`，因此每次真正读取都会留下一条记录。

```python [once.py]
def inspect(read):
    try:
        ids = read()
    except TimeoutError:
        return {"known": False, "ids": None}
    return {"known": True, "ids": ids}

def observe(timeout):
    attempts = []

    def counted():
        attempts.append("business")
        if timeout:
            raise TimeoutError
        return ["BZ-017"]

    report = inspect(counted)
    print(report["ids"], attempts)

observe(True)
observe(False)
```

```text
None ['business']
['BZ-017'] ['business']
```

第一行只知道查询未完成，第二行拿到了业务流水号。两次各读一次，互不累积。与上一个例子对照，`None` 表示未知，`[]` 表示成功查空。后面的核对引擎依赖这个区别来判断能否报告缺单。

**从业务需求到项目架构 · 03 / 32** · [本篇目录](../catalog#capstone) · [运行与复现](../reference#capstone) · [下载示例工程](/workshop.zip)
