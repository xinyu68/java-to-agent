# 综合实战 · 实现 Mini Coding Agent

最后一章把定位、编辑、验证和反馈连起来。你将亲眼看到一次 Agent 修正错误的全过程，也可以让它故意一直做错，检查系统能不能及时停下。

## 不开电脑，先做一次人工执行

任务是为 `list_tasks(rows, owner, limit)` 增加可选状态筛选。Alice 的记录按新到旧排列为 03 OPEN、02 DONE、01 DONE。Bob 有一条更新的 04 DONE。

```text [先预测，再展开]
原函数只接受三个参数。新增的四个测试都传入状态。
第一轮选择 after_limit。Alice 查两条 DONE。
第二轮根据失败用例改选 before_limit。
问题一，哪条旧调用在三版程序里都能通过？
问题二，第一轮失败时还剩哪两个业务错误？
问题三，第二轮通过后，谁有权决定是否合并？
```

::: details 对照执行结果
旧调用 `list_tasks(rows, "alice", 2)` 都返回 03 和 02。第一轮按状态取两条时丢掉 01，只取一条时连 02 也看不到。第二轮测试通过只产生候选 Diff，是否采用由开发者审查决定。
:::

## 在 PyCharm 中复现

1. 解压[示例工程](/workshop.zip)，打开含 `verify_coding.py` 的根目录，使用[项目 Python 3.12 解释器](../basics/pycharm)。
2. 右键运行 `verify_coding.py`。默认不需要 Java 服务、模型密钥、Git 仓库或外网请求。第一次安装依赖仍需获取依赖包。
3. 在 `coding/mini/agent.py` 的 `failures = check(candidate)` 后打断点。检查 `report` 中的基线、每轮候选和实际结果。程序退出后临时副本会自动清理。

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

最后两行最值得审。筛选在切片前发生，身份约束还在，不传状态时旧调用仍然有效。模型没有改动验收脚本，也没有写入你的项目。

## 读懂决策循环

<<< @/../examples/coding/mini/agent.py

`run` 依次创建基线、定位目标、先跑旧实现，再根据 `choose` 输出提出编辑。第一次调用看到签名失败。离线策略 `replay` 先选候选 A，只有看到 `fill_page` 具体漏掉 01，才改选 B。它按事先写好的逻辑复现一次纠错，没有训练模型，也没有从其他项目自动学会分页。

每次候选都从固定基线生成。控制器保留每一轮的 Diff 和失败明细，打印函数只显示最后一份差异。需要比较两轮时，可以在 PyCharm 的调试器中分别展开 `steps[0]` 和 `steps[1]`。

::: details 查看程序入口与默认离线开关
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

判定质量时把结果和代价一起记录。默认策略与首次选对都能满足本题，前者多执行一次候选测试。一直选错累计两个候选，仍未满足需求。不要通过提高轮数把策略缺陷藏起来。

## 选修，替换为真实模型

在 PyCharm 中**复制**一个运行配置，只对新配置填写 `CODING_LAB_LIVE=1`、受支持的 `OPENAI_MODEL` 和自己的 `OPENAI_API_KEY`。确认该模型与账户支持 Responses API 的结构化输出。密钥留在本机安全配置中，不写入代码、截图或共享运行配置。真实请求将发送固定教学需求、函数摘要与失败样例，可能产生费用。

程序通过 `client.responses.parse` 请求一个 `Edit`。模型只能选择两个位置之一。默认上限为两轮，每轮最多发一次请求，SDK 自动重试关闭。拒答、结构不符合约定或请求异常会中断。可选模式没有保证固定的轮数和输出，课堂验收使用离线回放与模拟 HTTP 响应。

::: details 怎样验证模型没有绕过控制逻辑
在 PyCharm 运行 `tests/test_coding_agent.py`。其中 `test_offline_structured_response` 使用真实 Python SDK 和本地 HTTP 替身，检查请求结构、解析和单轮成功。`test_reject_extra_instruction` 校验附带路径的动作被拒，`test_timeout_stops_iteration` 模拟子进程超时。它们没有调用真实供应商。

<<< @/../examples/tests/test_coding_agent.py
:::

## 把这次练习迁回日常开发

| Mini Agent 的步骤 | 在真正的 Java 和 Python 工程里问自己 |
|---|---|
| 定位 `history.py` | 入口、调用者、DTO 和 SQL 是否都找到了 |
| 读取合成样本 | 预期值谁确认的，能否反驳一个错误方案 |
| 两个可控候选 | 是否限制了文件、操作权限、时间和费用 |
| 测试旧实现和新补丁 | 是同一个失败先出现再消失，还是测试被改弱了 |
| 输出 REVIEW_REQUIRED | 谁对最终行为负责，失败时怎么恢复 |

::: details 自测 · 为什么演示结束后找不到新增的状态筛选接口？
这里修改的是临时仓库中独立的教学函数。实战一的 HTTP 接口仍然只接受 limit 和 cursor。要给真实接口加筛选，还需明确允许状态、游标与筛选条件的组合、索引和 Java 转发行为。
:::

::: details 面试追问 · 能否说已经开发了一个媲美通用编程工具的系统？
能展示的是一个有明确任务、受限动作、自动化验证、反馈和人工交接的实验。它无法任意理解陌生仓库或生成通用编辑。陈述时给出样本、验证方法、失败条件与局限，比只展示成功截图更有解释力。
:::

## 自己动手，先关掉编程助手

在一个独立练习文件里手写 `list_tasks`。增加一个需求，`status` 为空字符串时拒绝，省略时仍然返回全部可见状态。先写失败测试，再补实现，最后解释一次为什么不能先分页后过滤。

::: details 参考解法与验收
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

给同伴看你的失败样本、最小 Diff 和复测记录。能独立解释为什么旧调用不受影响，为什么 Bob 的记录不会进入结果，以及这份内存实现迁移到数据库时要改变什么，才算完成这道练习。
:::

**从零开发一个 Coding Agent** · [本篇目录](../catalog#coding) · [实验环境与复现](../reference#coding)

延伸阅读 · [回到第十一篇目录](../catalog#coding) · [任务与练习资料](../reference#coding) · [OpenAI 结构化输出](https://developers.openai.com/api/docs/guides/structured-outputs)
