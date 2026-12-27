# 实现代码修改与自动验证

假设助手说“我已经实现状态筛选，核心测试通过”。你最想看到哪三样东西？本章的答案是**改动前的失败、相对同一基线的补丁、能区分两种实现的复测结果**。

## 先审两份补丁

两份方案都保留原有请求的用户范围，新增 `status=None`。两者的差异只在筛选与切片的先后。

```diff [候选 A]
-def list_tasks(rows, owner, limit):
+def list_tasks(rows, owner, limit, status=None):
     visible = [r for r in rows if r["owner"] == owner]
-    return visible[:limit]
+    return [r for r in visible[:limit] if status is None or r["status"] == status]
```

```diff [候选 B]
-def list_tasks(rows, owner, limit):
+def list_tasks(rows, owner, limit, status=None):
     visible = [r for r in rows if r["owner"] == owner]
-    return visible[:limit]
+    matched = [r for r in visible if status is None or r["status"] == status]
+    return matched[:limit]
```

两份补丁对不传状态的旧调用都正确。用 04 属于 Bob 且为 DONE，03 属于 Alice 且为 OPEN，02 与 01 属于 Alice 且为 DONE 的有序样本重算。

| 验收项 | 输入 | 期望 | A | B |
|---|---|---|---|---|
| old_call | Alice，2，省略状态 | 03、02 | 03、02 | 03、02 |
| fill_page | Alice，2，DONE | 02、01 | 02 | 02、01 |
| limit_one | Alice，1，DONE | 02 | 空 | 02 |
| owner | Bob，2，DONE | 04 | 04 | 04 |
| empty | Bob，2，OPEN | 空 | 空 | 空 |

第一行通过时，仍然可能漏掉中间两项。这也是为什么测试预期要在查看实现前准备。

## 从结构化动作到最小 Diff

执行器拿到 `{"placement":"before_limit"}` 后，按以下顺序工作。

1. 用 `Edit` 检查枚举和额外字段。路径、任意命令与源码都不在动作协议里。
2. 确认目标是临时副本里的固定 `history.py`，内容仍然等于教学基线。如果已经变化，停止并重新核对。
3. 取事先编写的模板，插入可选参数和筛选逻辑。每轮从新副本生成，第二轮不叠加第一轮的错误补丁。
4. 用 `difflib.unified_diff` 展示差异，交给固定的测试程序。这里生成的补丁只用于审查，程序不会把它应用到你的真实工程。

<<< @/../examples/coding/mini/runner.py

## 语法检查通过，旧页面却空了

前面的补丁将新参数放在末尾。现在单独考察另一种容易通过审查的写法，把有默认值的 `status` 插到 `limit` 前面，再给 `limit` 一个默认值。两份实现都先筛身份和状态，最后取前几条，唯一要观察的是参数顺序。

`signature` 来自标准库 `inspect`，能读出函数的参数声明。`bind` 按实际调用规则把值对应到参数名，尚未执行函数体。`binding.arguments` 只列显式绑定的参数，所以未传的 `limit` 用 `get` 读取时是 `None`，真正执行时用的是默认值 20。

<<< @/../examples/try_contract_review.py#calls [try_contract_review.py · 两个签名和两种旧调用]

```python [配套工程 · 比较入口]
from try_contract_review import broken, compare, compatible

for method in (broken, compatible):
    print(method.__name__, *compare(method))
```

```text
broken None 2 [] ['03', '02']
compatible 2 None ['03', '02'] ['03', '02']
```

从方法名往右，依次是原位置调用显式传给 `limit` 和 `status` 的值、位置调用的结果、具名调用的结果。第一行把数字 2 当作状态，数据里只有 `OPEN` 与 `DONE`，所以得到空列表。只运行 `limit=2` 的测试，两份实现都会通过。

一个更可靠的回归断言是旧的两种调用均要按原顺序返回 03、02。然后再看用户新要求的 `DONE` 筛选是否返回 02、01。两类证据互相独立。

## 把候选和测试放在不同的位置

`CHECK` 保存的是作者编写的固定验证程序。它通过 `runpy.run_path` 加载临时目录中的教学函数。先检查内容是否为原始版本或两种受控候选，再启动子进程。不能把这个执行器直接拿来运行自由生成的 Python 文件。

| 设置 | 解决的问题 | 仍存在的边界 |
|---|---|---|
| `sys.executable` 和固定参数列表 | 复用项目解释器，模型不拼命令 | 依然需要可信的本地解释器 |
| `-I -S -B` | 减少外部 Python 配置影响，不写字节码缓存 | 不限制操作系统文件和网络访问 |
| 临时目录与精简环境 | 无需把主工程和 API 凭据传给测试 | 临时目录不能替代安全沙箱 |
| 5 秒测试超时 | 避免一次验证无限等待 | 不代表整次模型请求时限 |
| `check=True` | 解释器异常或非零退出可被识别 | 业务失败作为结构化列表另行处理 |

本例中进程退出码为 0，仍可能返回两条失败记录。反过来，解释器无法启动也不能说明某个业务条件写错了。判断器要先确认测试正常执行，再检查业务断言。

## 第一轮失败后应该返回什么

下面的配套代码给一个全新的临时目录应用候选 A，展示基线有几项失败，再逐条列出剩余问题。

```python [first_candidate.py]
from pathlib import Path
from tempfile import TemporaryDirectory
from coding.mini.repo import checkout
from coding.mini.runner import Edit, check, patch

with TemporaryDirectory() as folder:
    path = Path(folder)
    checkout(path)
    print("原始失败数", len(check(path)))
    patch(path, Edit(placement="after_limit"))
    for case in check(path):
        print(case["test"], case["expected"], case["actual"])
```

```text [基线与候选 A]
原始失败数 4
fill_page ['02', '01'] ['02']
limit_one ['02'] []
```

基线有四个新调用传入第四个参数，原函数不支持，故失败。候选 A 解决了签名兼容，却没有正确完成筛选。现在给修复者的反馈应该是两条具体反例，无需发整套项目日志。

::: details 第一次运行就显示 0 个失败，是否直接结束？
先确认需求确实已被覆盖。若连旧版都能通过新增状态测试，很可能没有真正传递状态、没有断言，或测试只用了全部为 DONE 的数据。验证器的可信度要靠错误实现提供反证。
:::

::: details 怎么扩展到允许更自由的代码修改？
需要独立隔离的运行环境、受限文件和网络权限、资源配额、可信基线和不可随候选修改的验收。先审查差异，再决定能否执行。简单地把模型返回的文本写到临时目录再运行，并不满足这些条件。
:::

## 两次生成相同的补丁，能否原地应用两次

`test_same_patch_on_clean_copy_only` 在两个空目录中分别生成 `before_limit` 的差异。两份 Diff 完全一致。在任一已经修改过的目录再应用一次，会得到 `ValueError: 练习基线已变化`，测试还逐字节核对了第二次尝试前后的文件。

| 输入 | 经过的检查 | 结果 |
|---|---|---|
| 新副本，`after_limit` | 基线一致，生成 A | 还剩两条业务失败 |
| 新副本，`before_limit` | 基线一致，生成 B | 五条通过，交给人审查 |
| 已经应用 B 的副本，再次提交 B | 当前文件不再等于原始版本 | 拒绝，不写入第二次 |

这条约束的意义是让候选始终对着同一个已知输入生成。真实仓库里目标文件已经发生变化时，需要重新取得当前版本、核实上下文，再决定哪些改动仍然成立。

**从零开发一个 Coding Agent** · [本篇目录](../catalog#coding) · [实验环境与复现](../reference#coding)

延伸阅读 · [Python 差异比较](https://docs.python.org/zh-cn/3.12/library/difflib.html) · [子进程与超时](https://docs.python.org/zh-cn/3.12/library/subprocess.html) · [回归用例设计](./tests)
