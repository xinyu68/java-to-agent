# 综合实战 · 实现 Mini Coding Agent

这次回放从一个旧函数开始。每一轮都能看到执行器拿到了什么，为什么拒绝上一份候选，何时必须停下。例子中的程序只处理三个合成文件，默认使用固定策略。

## 从四条失败到两条，再到零条

Alice 的记录从新到旧是 03 OPEN、02 DONE、01 DONE。Bob 有一条更新的 04 DONE。需求是在 `list_tasks(rows, owner, limit)` 上增加可选的状态筛选，不传状态要保持原有行为。

| 版本 | Alice 查两条 DONE | Alice 查一条 DONE | 未通过的检查 |
|---|---|---|---:|
| 旧函数 | 不接受第四个参数 | 不接受第四个参数 | 4 |
| A，先取页 | 只有 02 | 空 | 2 |
| B，先筛选 | 02、01 | 02 | 0 |

三版的旧调用都能返回 03、02。第一轮能接收参数，却在筛选之前把 01 切掉了。取一条时甚至只会先拿到 03 OPEN。执行器把这两条失败交给策略，第二轮才换成 B。

## 一次离线执行留下哪些证据

`verify_coding.py` 输出的前四行是定位和运行记录。中间带 `-` 和 `+` 的行分别表示删去和新增的代码。最后一行指出下一步由谁接手。

```text [默认运行结果]
定位 history.py 1 调用点 ['api.py:5']
基线失败 4
第 1 轮 after_limit 失败 ['fill_page', 'limit_one']
第 2 轮 before_limit 失败 []
--- a/history.py
+++ b/history.py
@@ -1,3 +1,4 @@
-def list_tasks(rows, owner, limit):
+def list_tasks(rows, owner, limit, status=None):
     visible = [r for r in rows if r["owner"] == owner]
-    return visible[:limit]
+    matched = [r for r in visible if status is None or r["status"] == status]
+    return matched[:limit]
REVIEW_REQUIRED
```

最后两行最值得审。筛选在切片前发生，身份约束还在，不传状态时旧调用仍然有效。这里的离线策略没有调用模型。它只替换临时副本里的函数，未改验收脚本。

## 读懂决策循环

<<< @/../examples/coding/mini/agent.py

`run` 依次创建基线、定位目标、先跑旧实现，再根据 `choose` 输出提出编辑。第一次调用看到签名失败。离线策略 `replay` 先选候选 A，只有看到 `fill_page` 具体漏掉 01，才改选 B。它按事先写好的逻辑复现一次纠错，没有训练模型，也没有从其他项目自动学会分页。

每次候选都从固定基线生成。控制器保留每一轮的 Diff 和失败明细，打印函数只显示最后一份差异。`steps[0]` 保留候选 A 的两项失败，`steps[1]` 保留候选 B 的空失败列表。

::: details 可选 · 在 PyCharm 查看同一份执行记录
[示例工程](/workshop.zip)根目录包含 `verify_coding.py`。使用[Python 3.12 项目环境](../basics/pycharm)直接运行这个入口，默认不需要独立 Git 仓库、Java 或模型密钥。依赖安装好后可离线回放。运行结束时临时目录会清理。

<<< @/../examples/verify_coding.py
:::

## 改变策略，检验什么时候会停

```python [compare_policies.py]
from coding.mini.agent import run

for name, choose in [
    ("一直选错", lambda code, failures: {"placement": "after_limit"}),
    ("首次选对", lambda code, failures: {"placement": "before_limit"}),
]:
    report = run(choose, rounds=2)
    print(name, report["status"], len(report["steps"]))
```

```text
一直选错 STOPPED 2
首次选对 REVIEW_REQUIRED 1
```

判定质量时把结果和代价一起记录。默认策略与首次选对都能满足本题，前者多执行一次候选测试。一直选错时，两轮各有 `fill_page` 和 `limit_one` 两项失败。`STOPPED` 表示停止尝试，`REVIEW_REQUIRED` 表示交给人审查，两者都没有合并代码。

## 选修，替换为真实模型

默认示例不会联网。真实模式只适用于明确选择这一选项的单独运行配置，使用 `CODING_LAB_LIVE=1`、受支持的 `OPENAI_MODEL` 和自己的 `OPENAI_API_KEY`。确认该模型与账户支持 Responses API 的结构化输出。密钥留在本机安全配置中，不写入代码、截图或共享运行配置。真实请求将发送固定教学需求、函数摘要与失败样例，可能产生费用。

程序通过 `client.responses.parse` 请求一个 `Edit`。模型只能选择两个位置之一。默认上限为两轮，每轮最多发一次请求，SDK 自动重试关闭。拒答、结构不符合约定或请求异常会中断。可选模式没有保证固定的轮数和输出，课堂验收使用离线回放与模拟 HTTP 响应。

::: details 怎样验证模型没有绕过控制逻辑
`tests/test_coding_agent.py` 中的  `test_offline_structured_response` 使用真实 Python SDK 和本地 HTTP 替身，检查请求结构、解析和单轮成功。`test_reject_extra_instruction` 校验附带路径的动作被拒，`test_timeout_stops_iteration` 模拟子进程超时。它们没有调用真实供应商。

<<< @/../examples/tests/test_coding_agent.py
:::

## 这个例子能解释日常开发里的哪些决定

| Mini Agent 的步骤 | 在真正的 Java 和 Python 工程里问自己 |
|---|---|
| 定位 `history.py` | 入口、调用者、DTO 和 SQL 是否都找到了 |
| 读取合成样本 | 预期值谁确认的，能否反驳一个错误方案 |
| 两个可控候选 | 是否限制了文件、操作权限、时间和费用 |
| 测试旧实现和新补丁 | 是同一个失败先出现再消失，还是测试被改弱了 |
| 输出 REVIEW_REQUIRED | 谁对最终行为负责，失败时怎么恢复 |

::: details 为什么演示结束后找不到新增的状态筛选接口？
这里修改的是临时仓库中独立的教学函数。实战一的 HTTP 接口仍然只接受 limit 和 cursor。要给真实接口加筛选，还需明确允许状态、游标与筛选条件的组合、索引和 Java 转发行为。
:::

::: details 能否说已经开发了一个媲美通用编程工具的系统？
能展示的是一个有明确任务、受限动作、自动化验证、反馈和人工交接的实验。它无法任意理解陌生仓库或生成通用编辑。陈述时给出样本、验证方法、失败条件与局限，比只展示成功截图更有解释力。
:::

::: details 一个额外需求 · 省略状态和传空字符串要分开

假设另一份规格明确要求拒绝空字符串。这里提供一个单独的完整实现。它比上面的五项检查多了一项业务约束，原来的两个候选都没有实现它。

```python [independent_check.py]
def list_tasks(rows, owner, limit, status=None):
    if status == "":
        raise ValueError("状态不能为空字符串")
    mine = (r for r in rows if r["owner"] == owner)
    matched = [r for r in mine if status is None or r["status"] == status]
    return matched[:limit]

rows = [
    {"owner": "bob", "status": "DONE", "id": "04"},
    {"owner": "alice", "status": "OPEN", "id": "03"},
    {"owner": "alice", "status": "DONE", "id": "02"},
]
assert list_tasks(rows, "alice", 1)[0]["id"] == "03"
assert list_tasks(rows, "alice", 1, "DONE")[0]["id"] == "02"
try:
    list_tasks(rows, "alice", 1, "")
except ValueError:
    print("空状态被拒，旧调用与筛选通过")
else:
    raise AssertionError("空状态未被拒绝")
```

```text
空状态被拒，旧调用与筛选通过
```

默认值 `None` 代表没有筛选条件，空字符串会在读数据之前被拒绝。业务一旦区分这两个输入，简单地写 `if not status` 就会把两者混在一起。
:::

## 换个仓库，怎样核实一次跨语言改动

前面的选择器只有两个固定答案。要看这套检验方法能否迁移，可以换成一个没有展示过的本地双模块样本。这里由维护者修改临时副本、编译 Java 8 客户端、启动 FastAPI，再分别从 Python 入口与 Java 客户端核对结果。**这是一份跨模块验证记录，没有拿它给模型打分。**

### 先固定输入和预期

账单金额按分存储，三笔分别为 99、100、101。省略最小金额应返回三笔，传 100 时包含刚好 100 的那笔。验证还覆盖阈值 99、101 和 102。预期在改动之前单独确定。

| 版本 | 传 100 得到 | 五组输入里通过几组 | 这次用时 |
|---|---|---:|---:|
| 基线，Java 只请求 `/bills` | 99、100、101 | 2/5 | 2.37 秒 |
| 只让 Java 透传 | 99、100、101 | 2/5 | 1.63 秒 |
| Python 增加严格大于条件 | 101 | 2/5 | 1.98 秒 |
| Python 改为大于等于 | 100、101 | 5/5 | 1.72 秒 |
| 撤回两处源码后重新编译 | 99、100、101 | 2/5 | 1.71 秒 |

一组通过要求两个入口都和预期一致。基线恰好能通过“省略”和“阈值 99”。严格大于版本能通过“省略”和“阈值 102”。同样的 2/5 掩盖了完全不同的问题。

### 两处代码各改变什么

`args[0]` 是本机服务地址，第二个参数是可省略的金额。这里只展示请求路径的改动。Java 负责把整数传出去，最小金额是否包含边界由 Python 实现。

```diff [Java 8 客户端节选]
 String path = "/bills";
+if (args.length == 2) {
+    path += "?min_cents=" + Integer.parseInt(args[1]);
+}
```

仅做上面这一步，旧 Python 接口依然返回三笔。直接请求 Python 也得到三笔，排查可以从服务端继续。首次筛选把 100 一起剔除了，最后一行只需修正比较符号。

```diff [FastAPI 查询节选]
 def bills(min_cents: int | None = None):
     if min_cents is None:
         return AMOUNTS
-    return [c for c in AMOUNTS if c > min_cents]
+    return [c for c in AMOUNTS if c >= min_cents]
```

修正后，省略及阈值 99 都返回三笔，100 返回两笔，101 只剩一笔，102 为空。回退时把两个源文件恢复到起点，逐字节核对一致，再重新编译。工作树无差异，最初的失败也随之复现。

以上是一次本机记录，每行包含编译、启动、五组双端核对与停止，只用于说明检查范围。验证脚本没有请求外部模型，开发会话的 Token 用量和费用未采集，时间不能用来比较线上服务速度。

**从零开发一个 Coding Agent** · [本篇目录](../catalog#coding) · [实验环境与复现](../reference#coding)

延伸阅读 · [回到第十一篇目录](../catalog#coding) · [配套代码与复现说明](../reference#coding) · [OpenAI 结构化输出](https://developers.openai.com/api/docs/guides/structured-outputs)
