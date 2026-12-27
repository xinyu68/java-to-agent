# 可重放的异步文档导入器

[上一章](./quality)从目录里读文件。现在换成从远端按编号读文档，第一次收到这样的结果。

| 编号 | 远端第一次返回 | 这时能确定什么 |
|---|---|---|
| 1 | `"# 甲\n文"` | 读到了文字，标题和正文看起来都正常 |
| 2 | 读取超时 | 还没有拿到文字 |
| 3 | `"缺标题"` | 读到了文字，但内容不符合标题规则 |

只给编号 2 再读一次的机会，就叫做这次导入中的**重放**。编号 3 也不能入库，但再发一次同样的请求并不会替它补上标题。分清谁需要重读，取决于先把“读到文本”和“文本合格”分开。

## 看懂两份读取报告

报告里有两个字典。`success` 按编号保存读到的文本，`failed` 按编号保存读取超时。第二次读取使用一份新的报告，这样最终成功了，也能知道第一次曾经发生过什么。

先把网络和异步都放到一边，直接看报告里的数据。`sorted(字典)` 取出键并排序。`a | b` 把两个字典合成新字典，原字典不变。如果两边有同一个键，右边的值会覆盖左边。这里第二轮只读之前没拿到的编号，正常情况下两个成功字典不会出现相同的键。

```python
first_success = {1: "# 甲\n文", 3: "缺标题"}
first_failed = {2: "timeout"}
print("重读编号", sorted(first_failed))

retry_success = {2: "# 乙"}
contents = first_success | retry_success
print("首轮读到", sorted(first_success))
print("两轮合计", sorted(contents))
for key in sorted(contents):
    print(key, repr(contents[key]))
```

```text
重读编号 [2]
首轮读到 [1, 3]
两轮合计 [1, 2, 3]
1 '# 甲\n文'
2 '# 乙'
3 '缺标题'
```

到这里，编号 3 仍然在成功读取的字典里。真正检查标题时，才会把它归到“内容拒绝”。假如只保存一个笼统的“失败列表”，编号 2 和 3 就很容易被一起送去重读。

## 先用一个异步函数走完两轮

先不加队列，按顺序读，容易看清是谁发起了第四次调用。`Counter` 是标准库里用来计数的字典，没出现过的编号取出来是 0。每次进入 `read` 就加 1。`await asyncio.sleep(0)` 让其他任务有机会运行，这里用它模拟等待，不会访问网络。

`read_batch` 只处理一次读取。外层 `main` 拿到报告后，才决定是否再调用一次。第二次仍然返回成功和超时两份结果，代码不会再开启第三轮。

```python
import asyncio
from collections import Counter


async def read_batch(ids, read):
    success = {}
    failed = {}
    for key in ids:
        try:
            success[key] = await read(key)
        except TimeoutError:
            failed[key] = "timeout"
    return success, failed


async def main():
    samples = {1: "# 甲\n文", 2: "# 乙", 3: "缺标题"}
    calls = Counter()

    async def read(key):
        calls[key] += 1
        await asyncio.sleep(0)
        if key == 2 and calls[key] == 1:
            raise TimeoutError
        return samples[key]

    first, failed = await read_batch(samples, read)
    retry, remaining = {}, {}
    if failed:
        retry, remaining = await read_batch(sorted(failed), read)

    print("首轮超时", failed)
    print("第二轮读到", retry)
    print("最终读到", sorted(first | retry), "仍超时", remaining)
    print("读取次数", dict(calls))


asyncio.run(main())
```

```text
首轮超时 {2: 'timeout'}
第二轮读到 {2: '# 乙'}
最终读到 [1, 2, 3] 仍超时 {}
读取次数 {1: 1, 2: 2, 3: 1}
```

第一次进入 `read(2)` 时，`calls[2]` 从 0 变成 1，满足超时条件。第二次仍然使用同一个 `read`，它记住的是同一份 `calls`。这时计数变成 2，条件不再成立，程序终于能读到 `"# 乙"`。

这里把字典 `samples` 直接传给了 `read_batch`。`for key in ids` 遍历字典时得到的是编号。这个例子约定每个编号只对应一份文档。如果真实输入允许同一个编号出现两次，需要先确定是合并还是分别处理，否则字典会把两次结果写到同一个位置。

## 编号 3 在哪里被拒绝

拿到两轮合并的 `contents` 以后，对每份文本重复上一章的流程。先用 `parse` 拆标题和正文，再交给 `Record` 限制标题长度。每份文档都有自己的 `try`，其中一份不合格不影响下一份。

| 编号 | `parse` 的结果 | 建模结果 | 最终记录 |
|---|---|---|---|
| 1 | `('甲', '文')` | 合格 | 成功，正文是“文” |
| 2 | `('乙', '')` | 合格，允许正文为空 | 成功，正文是空字符串 |
| 3 | 抛出 `ValueError` | 没有进入建模 | 内容拒绝，缺少标题标记 |

最终只需要三个去向。`accepted` 放合格文档，`rejected` 放读到了却不合格的文档，`retry.failed` 放两次都读不到的编号。`first.failed` 是历史记录，不能再作为一类最终失败去相加，否则已经恢复的编号 2 会被统计两次。

## 并发时，谁负责收尾

顺序读取时要等上一份结束才开始下一份。沿用[有界队列](./queue)可以让两份文档同时等待远端返回。外层“先读一批，只对超时项再读一批”的规则不需要变，变化主要在 `read_batch` 内部。

| 位置 | 负责什么 | 为什么放在这里 |
|---|---|---|
| `Report` | 每轮保存成功、超时和正在读取的数量 `active` | `field(default_factory=dict)` 在创建每份报告时新建字典，两轮不会共用结果 |
| `read_batch` | 创建容量为 2 的队列，交给两个消费者 | 最多两份正在读取，另外最多两份在队列里等 |
| `consume` 内层 `finally` | 每次开始读取就增加 `active`，结束时减回去 | 成功、超时或读取中途取消都要归还计数 |
| `consume` 外层 `finally` | 每取出一项，最终都调用 `task_done()` | 两个结束标记 `None` 也占队列任务数，少一次就可能让 `join()` 一直等 |
| `import_batch` | 两轮读取后，逐份解析并校验 | 内容问题只影响这一份，不会让读取任务组提前中止 |

这里的 `Report` 用 `@dataclass` 定义。它根据字段生成初始化方法，`Report()` 就能获得一份有默认值的统计记录。`Record` 仍然使用 Pydantic，负责检查外部传入的数据。

为什么消费者只接住内置 `TimeoutError`？如果把标题解析直接塞进 `read`，编号 3 的 `ValueError` 就会从消费者逃出去。`TaskGroup` 遇到这种未处理的异常会取消其他还在运行的任务，退出时可能抛出异常组。一个缺标题的文件就可能影响整批。真正接 HTTPX 时，可以在[查询适配器](./mock)里把约定可重试的 `ReadTimeout` 翻译为 `TimeoutError`，其他错误保留原来的含义。

::: details 完整程序 · 两个消费者、两轮报告和三组故障

下面是一份独立的 Python 3.12 脚本，使用 Pydantic 2。PyCharm 的 **Run** 会顺序执行三个场景。每个场景都创建新的计数器，不需要另外准备文件或服务。

读代码时可以先看 `main` 里的三次 `demo`。第二个参数决定编号 2 是始终超时，还是只在第一次超时。第三个参数是编号 3 的文本。`import_batch` 把前面几步连起来，`read_batch` 则是处理一轮读取的具体实现。

<<< @/../examples/engineering/e15_retry.py [engineering/e15_retry.py]

```text
第二次恢复 首轮超时 {2: 'timeout'}
通过 {1: ('甲', '文'), 2: ('乙', '')}
内容拒绝 {3: 'ValueError'} 仍超时 {}
读取次数 {1: 1, 2: 2, 3: 1} 总数 4
仍在读取 0 0
持续超时 首轮超时 {2: 'timeout'}
通过 {1: ('甲', '文')}
内容拒绝 {3: 'ValueError'} 仍超时 {2: 'timeout'}
读取次数 {1: 1, 2: 2, 3: 1} 总数 4
仍在读取 0 0
标题过长 首轮超时 {2: 'timeout'}
通过 {1: ('甲', '文'), 2: ('乙', '')}
内容拒绝 {3: 'ValidationError'} 仍超时 {}
读取次数 {1: 1, 2: 2, 3: 1} 总数 4
仍在读取 0 0
```

两个消费者各需要一个 `None` 才会退出。`queue.join()` 等待每一项都被处理，`TaskGroup` 退出时还会等消费者真正结束。程序在整理结果时才按编号排序，因此展示顺序不要求读请求按某个次序完成。
:::

## 同样读了四次，结果可以有三种

| 场景 | 成功编号 | 内容拒绝 | 两次都超时 |
|---|---|---|---|
| 编号 2 第二次恢复 | 1、2 | 3 缺标题，`ValueError` | 无 |
| 编号 2 持续超时 | 1 | 3 缺标题，`ValueError` | 2 |
| 编号 2 恢复，编号 3 的标题有 81 个字 | 1、2 | 3 长度越界，`ValidationError` | 无 |

三种情况都是 `{1: 1, 2: 2, 3: 1}`，两轮结束时 `active` 都是 0。只检查总数 4 还不够，把编号 3 重读一次而漏掉编号 2 的重试也能凑出 4。按编号核对，再检查每个编号恰好有一个最终去向，才能分辨这些问题。

::: details 选读 · 换成工程里的多个文件之后
配套工程 `e11a_pipeline.py` 保存队列和统计，`importer/parser.py` 拆分标题，`e15_quality.py` 定义文档模型。`e15b_replay.py` 复用这些部件，返回的 `BatchResult` 把成功、拒绝、首轮报告、重读报告放在四个有名字的字段里。`tests/test_engineering_practice.py` 中的 `test_retry_excludes_bad_content` 覆盖了超时恢复和持续超时两条路径。

队列容量只限制排队的编号，报告里的成功文本仍然会随总量增长。大量文档适合分批处理、分批保存。这次重放也只限于读取，已经产生写入或扣费的操作需要另外处理重复提交。
:::

第二篇到这里，导入器已经能逐份解释结果。下一篇[从 Spring MVC 到 FastAPI](../fastapi/request)从一次 HTTP 请求进入 Python 函数开始，看看怎样把这样的业务逻辑交给接口调用。

延伸阅读 · [Python 3.12 异步队列](https://docs.python.org/zh-cn/3.12/library/asyncio-queue.html) · [任务组与取消](https://docs.python.org/zh-cn/3.12/library/asyncio-task.html#task-groups) · [数据类的默认工厂](https://docs.python.org/zh-cn/3.12/library/dataclasses.html#default-factory-functions)
