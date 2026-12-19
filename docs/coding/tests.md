# AI 辅助单元测试与集成测试

你请 AI 给调查列表补测试。它生成了十几条断言，检查 HTTP 200、返回列表、长度不超过 2。你故意把查询里的用户条件删掉，测试却全绿。这个实验说明，测试执行到了某一行代码，和测试能发现这一行写错，是两件事。

## 挑几条能让错误实现失败的数据

<CodingLab mode="tests" />

每种变异只改变一处行为。先勾选最普通的数据，再逐条引入混合身份、相同时间和下一页。看清哪个断言最先失败。这里只针对四个已知错误做对照，全部识别也不能推出所有边界都安全。

## 先写预期，再请 AI 补代码

| 测试输入 | 人工算出的正确答案 | 可以暴露的错误 |
|---|---|---|
| 04 属于 Bob，03、02、01 属于 Alice，Alice 查第一页 | 03、02，下一页锚点是 02 | 漏掉身份条件、先分页再过滤 |
| Alice 的 02 和 03 同秒，按 02、03 顺序交给排序器 | 03 必须在 02 之前 | 只按时间排序 |
| Alice 每页一条，锚点为 03 | 第二页仍有同秒的 02 | 只比较时间而跳过同秒记录 |
| Alice 查询 02 后的页面 | 只返回 01，下一页为空 | 非严格比较导致锚点重复 |
| Bob 恰好只有一条，每页一条 | 04，下一页为空 | 仅看本页是否填满就猜有下一页 |

关键在于预期值取自业务规则。若测试也调用被测函数来计算期望列表，同一处错误会同时影响“答案”和“答卷”。

```text [让助手编写测试的任务]
仅给 GET /tasks 补测试，不改生产代码。使用临时库。
先将例表逐项翻译成测试，明确期望的 ID 顺序和 next_cursor。
再单独补一条对照输入，证明漏写 owner 条件时测试会失败。
说明哪些依赖由替身代替，以及哪些真实边界还没验证。
```

## 用 pytest 参数化减少重复

下面的测试放在[配套工程](/workshop.zip)根目录的个人练习文件中。PyCharm 将运行方式选择为 pytest，点击函数旁边的运行按钮。它使用第十一篇四条固定样本，走真实 SQL 与 FastAPI 校验，不需要启动独立进程。

```python [test_page_answers.py]
import pytest
from fastapi.testclient import TestClient

from coding.history.api import history_app
from coding.history.fixtures import example_store

@pytest.mark.parametrize("key,limit,expected,next_id", [
    ("demo-a", 2, [3, 2], 2),
    ("demo-a", 3, [3, 2, 1], None),
    ("demo-b", 1, [4], None),
])
def test_answers(tmp_path, key, limit, expected, next_id):
    store = example_store(tmp_path / "page.sqlite")
    try:
        with TestClient(history_app(store)) as api:
            reply = api.get("/tasks", params={"limit": limit},
                            headers={"X-Demo-Key": key})
            assert reply.status_code == 200
            body = reply.json()
            assert [r["task_id"] for r in body["items"]] == [
                f"{n:032x}" for n in expected
            ]
            assert all(set(r) == {"task_id", "created", "status"}
                       for r in body["items"])
            assert body["next_cursor"] == (
                f"{next_id:032x}" if next_id is not None else None
            )
    finally:
        store.engine.dispose()
```

正确版本三组均通过。第一组要求两条有序结果，第二组验证页恰好填满时没有多余游标，第三组切换身份。`tmp_path` 让每组测试得到独立目录，`finally` 中释放连接池，断言失败也会执行。

::: details 展开课内测试，观察翻页之间插入一条新记录的情形
<<< @/../examples/tests/test_coding_history.py

`test_insert_between_pages` 先取第一页，向当前用户新增一条更晚的任务，再带旧锚点取第二页。新任务应该在刷新首页时出现，不应把刚看过的 02 挤到第二页。
:::

## Java 侧把边界选对

在 IDEA 运行 `coding/history/java` 中的 `HistoryTest.defaultsAndOwnership`。它通过 MockMvc 将请求送入 Java 控制器，使用 MockRestServiceServer 检查发往 Python 的 URL 和身份头。如果删掉转发课堂身份的代码，Python 内部的 pytest 不会报错，这个测试才有机会捕获问题。

另一个常见需求是确认“输入不合法时完全不读账本”。下一组工单实验使用 JUnit 5 的 `assertThrows` 和 Mockito 的 `verifyNoInteractions`，验证失败语义和副作用。以下节选可在 IDEA 打开 `coding/receipts/java/pom.xml` 后直接找到对应测试。

```java [ReceiptWriterTest.java 节选]
@Test
void refusesDuplicateOrdersBeforeLookup() {
    assertThrows(IllegalArgumentException.class,
            () -> ReceiptWriter.encode(ledger, "alice", "J1", Arrays.asList("A17", "A17")));
    verifyNoInteractions(ledger);
}
```

使用替身时应说明它代替了什么。这里没有查真实工单库，能确认的是重复订单在访问账本前被拦截。要证明序列化结果正确，仍要断言每个订单对应的票号，并让 Python 解析同一份 JSON。

::: details 自测 · 已有用户列表只返回公开字段，为什么同时断言 ID 和字段集合？
字段集合相同的两条数据可能分别属于不同用户。只检查字段会漏掉跨用户数据，只检查 ID 又会漏掉不该带出的完整证据或请求键。两个断言针对不同风险。
:::

::: details 面试追问 · 模拟服务已经验证请求，为什么还要启动两个进程跑一次？
替身往往重复了测试作者对上游的理解。Java 以为参数叫 cursor，Python 实际读取别的名字，两边的替身都可能通过。最后应使用真实服务串联请求，检查编码、鉴权、响应和错误映射。
:::

## 自己动手

关闭助手，给上面的参数化测试补一条“最大页大小为 50”的用例，再写一条“51 应被拒绝”的用例。让 AI 检查两条测试是否误把空页当成参数错误。

::: details 参考解法与验收
合法用例追加 `("demo-a", 50, [3, 2, 1], None)`。非法值独立断言 422，不能把错误响应当成正常列表解析。如果沿用示例中的 `api`，可在 `with TestClient(...)` 内添加以下对照请求。

```python
            invalid = api.get("/tasks", params={"limit": 51},
                              headers={"X-Demo-Key": key})
            assert invalid.status_code == 422
```

若新增测试只检查 `items` 缺失，返回 500 也可能通过。故意把预期 422 改为 200，确认该断言真的执行过。
:::

::: details 可复制的测试与验收记录模板
<<< @/../examples/coding/templates/acceptance.md
:::

**AI Code Review 与自动化测试** · [本篇目录](../catalog#coding) · [实验环境与复现](../reference#coding)

延伸阅读 · [pytest 参数化](https://docs.pytest.org/en/stable/how-to/parametrize.html) · [JUnit 5 断言](https://docs.junit.org/5.8.2/user-guide/) · [Mockito 交互验证](https://javadoc.io/static/org.mockito/mockito-core/4.5.1/org/mockito/Mockito.html)
