# Java 与 Python 常见隐蔽错误

分页已经修好。新一轮 AI 变更给首页加了缓存。单用户手动验证时非常快，可一切换到 Bob，页面上还是 Alice 的两条记录。先别让助手把缓存刷新一遍。你需要保留一组能证明错误的请求。

## Java 线程安全的 Map 也可能缓存错数据

```java [需要审查的教学片段]
private final Map<String, Page> pages = new ConcurrentHashMap<>();

Page firstPage(String owner, int limit) {
    return pages.computeIfAbsent("first:" + limit, key -> repository.list(owner, limit));
}
```

第一条请求以 Alice 的身份写入 `first:2`。第二条请求的 owner 变成 Bob，拼出的键仍是 `first:2`。查询函数根本没有执行，直接复用了另一位用户的结果。用单线程连续发两次请求就能复现，暂时不用引入并发压测。

`ConcurrentHashMap` 保护映射操作，无法替应用定义正确的业务键。当前练习可以先移除没有性能依据的缓存。若确实需要保留，至少要明确身份与租户范围、权限变化、筛选条件、游标、页面大小、过期和失效策略。缓存对象本身也不能被某个请求随意改写。

## Python 中换一种写法，仍可能共享同一份数据

把下面的脚本放进 PyCharm，一次运行内先后调用两次。

```python [shared_state.py]
def collect(owner, rows, output=[]):
    output.extend(row["id"] for row in rows if row["owner"] == owner)
    return output

rows = [{"id": "03", "owner": "alice"}, {"id": "04", "owner": "bob"}]
first = collect("alice", rows)
print(first)
second = collect("bob", rows)
print(second)
print(first is second)
```

```text
['03']
['03', '04']
True
```

默认参数表达式在函数定义时求值。第二次调用沿用第一次的列表，之前返回给调用者的对象也被修改了。若需要支持外部传入容器，用 `output=None` 加 `if output is None: output = []`。这个需求只要每次创建一份新列表即可。

```python
def collect(owner, rows):
    return [row["id"] for row in rows if row["owner"] == owner]
```

把改动放在测试数据之前，输出应依次变成 `['03']`、`['04']` 和 `False`。两段错误实现的语言不同，审查问题相同，**这份状态由谁创建、跨越了哪些请求、什么时候失效？**

## 跨越事务和异步边界时再问四次

| AI 建议 | 看起来合理的地方 | 要手动核对的证据 |
|---|---|---|
| 在 Java 的事务方法中等完整调查结果 | 业务步骤写在一个方法里 | 远程调用等待时是否占着数据库连接或行锁，超时后远端能否独立提交 |
| 将 DB 异常捕获后返回空列表 | 前端仍能正常展示 | 请求失败和真实空页是否被合并，事务是否按业务预期回滚 |
| 把 Python 路由改成 `async def` | 期望同时处理更多请求 | 内部调用是否仍是同步阻塞 I/O，是否会占用事件循环 |
| 去掉 `with` 方便返回查询迭代器 | 可以惰性消费结果 | 消费时连接是否还在，提前结束或异常时由谁释放 |

第十一篇的 `history` 路由采用同步 `def`，查询在 `with store.engine.connect()` 内完成读取。直接把路由改成异步并不会让同步驱动自动具备非阻塞能力。若要迁移，先检查调用链上的实际驱动和会话生命周期，再比较并发下的延时、连接池等待和错误率。

## 要求 AI 写出能推翻自己的实验

```text [第二轮审查任务]
你建议缓存查询。请先列出缓存键隐含的等价条件。
用两个用户、相同页大小、不同记录做最小复现，交换请求顺序再跑一次。
先保留失败断言，然后给出删除缓存和修正缓存键两种方案的成本。
不要通过改成全局锁、清空所有缓存或吞掉查询异常使测试通过。
```

如果助手只提交一组并发测试，看有没有单线程对照组。若单线程就出错，增加锁和调整线程数都没有抓住这个反例的根因。

::: details 自测 · 每条 SQL 都带 owner 条件，为什么还可能把数据给错用户？
缓存命中时 SQL 可能不会执行。即便 SQL 本身正确，结果被放入共享列表、复用的响应对象或范围过宽的缓存后，仍可能在返回之前混入别人的记录。
:::

::: details 面试追问 · 把数据库调用放进 asyncio.to_thread 就一定够吗？
还得核对连接或会话是否可以跨线程使用，是否应该在线程内部创建、关闭，线程池是否有界，以及请求取消后已开始的同步调用会如何结束。它能把阻塞工作移出事件循环，但不会自动撤销已提交的写入。
:::

## 自己动手

先不用 AI，把错误缓存缩小成一个 Python 字典实验。交换访问者先后顺序，确认谁先访问，另一位就会读到谁的答案。然后只改键，让旧测试从失败变成通过。

::: details 参考解法与验收
```python [scope_test.py]
def check(order):
    data = {"alice": ("03", "02"), "bob": ("04",)}
    cache = {}
    for owner in order:
        limit = 2
        key = (owner, limit)
        if key not in cache:
            cache[key] = data[owner][:limit]
        assert cache[key] == data[owner][:limit]

check(["alice", "bob"])
check(["bob", "alice"])
print("两个方向都通过")
```

将 `key = (owner, limit)` 临时改成 `key = limit`，第二个用户的断言会失败。修复后应看到“两个方向都通过”。实验只覆盖单租户的静态首页，不能作为真实缓存的一整套设计。
:::

**AI Code Review 与自动化测试** · [本篇目录](../catalog#coding) · [实验环境与复现](../reference#coding)

延伸阅读 · [Java 8 ConcurrentHashMap](https://docs.oracle.com/javase/8/docs/api/java/util/concurrent/ConcurrentHashMap.html) · [Python 的默认参数](https://docs.python.org/3.12/tutorial/controlflow.html#default-argument-values) · [Python 协程与在线程中运行](https://docs.python.org/3.12/library/asyncio-task.html) · [第十篇事务边界](../hybrid/consistency)
