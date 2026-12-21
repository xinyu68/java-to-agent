# Deep Agents 深度智能体开发

客服让我们整理 A17，再交一位同事复核。有一段资料要跨步骤复用，有一个子任务要交出去，还要看到哪些工作真的完成。上一章用明确的交接条件约束角色，这一章用 Deep Agents 的实际工具跑通同一条路径。

## 先把成功条件写在模型外面

订单 10:00 已支付。10:20 查询成功，仍无发放记录。A1 要求等待 15 分钟。现在可以给出“超过宽限期，转人工复核”的建议。不得直接建单。

| 步骤 | 本次产物 | 用什么验收 |
|---|---|---|
| 列计划 | 复核 A17，状态 in_progress | 待办工具返回成功 |
| 写证据 | 虚拟文件 `/cases/A17.md` | 写工具回执存在 |
| 读证据 | 同一订单、时间与规则 | 读回内容包含原始证据 |
| 发给复核员 | task 指向 reviewer | 子任务返回复核意见 |
| 更新计划 | 状态 completed | 五次回执都成功，最终待办确实已完成 |

最后一项只表示**材料整理和建议完成**。是否允许建单仍由业务系统控制。没有复核意见，计划即使标成 completed 也不能交付。

## 在 PyCharm 准备独立环境

本章是选修。先[下载配套工程](/workshop.zip)，在 PyCharm 的 Python Interpreter 中新建一个 Python 3.12 虚拟环境，不继承其他包。打开 `deep_lab/requirements.txt` 按文件安装。给 `try_deepagents.py` 的运行配置选择该解释器，其余课程继续用原环境。

本次实测 Deep Agents 0.7.53、LangChain 1.7.0、langchain-core 1.9.5 和 LangGraph 1.3.5。模型响应预先编排，执行图、虚拟文件、待办和子任务由真实框架处理。脚本不需要 API Key，也不读取你的工作文件。

## 把不确定的决策替换成脚本

让同一批动作每次都出现，方便检查中间回执。`Script` 继承 LangChain 的测试模型。把它想成 Java 测试里按顺序返回结果的桩。`bind_tools` 不推断应该用哪个工具，`action` 直接构造模型消息。虚构一个未注册的名字，框架仍会在分派阶段拒绝。

<<< @/../examples/try_deepagents.py#model [try_deepagents.py · 模型边界]

接下来定义父任务和一名复核员。先在纸上读一下这三个输入。

```python
PATH = "/cases/A17.md"
NOTE = "A17 · 已支付，10:20 仍无发放记录。规则 A1 要求等 15 分钟。"
CHECK = "超过宽限期，转人工复核。"
```

<<< @/../examples/try_deepagents.py#build [try_deepagents.py · 注册待办和子任务]

- `StateBackend()` 将文件放入图状态。这里的绝对样式路径属于虚拟文件系统。在这个实验里没有配置跨进程持久化，也不会在电脑根目录生成文件。
- `write_todos` 每次收到一份新的待办列表。这里仅有一条，若有多项，应先检查有没有意外丢掉其他未完成项。
- `task` 的 `subagent_type` 对应注册名，`description` 携带这次复核所需的合成事实。子任务收到的是显式传入的证据。本例用固定的 NOTE 重放这一步，并单独校验读回内容，不能据此证明模型会自行摘录正确事实。
- 子任务声明 `tools=[]`，没有另加业务写工具。框架仍可能提供内置工具。角色文字和空业务工具列表都不能替代数据隔离、后端权限检查和执行沙箱。

## 为什么要检查每个 ToolMessage

右键运行 `try_deepagents.py`。真实工具返回会写进消息历史。只看最后一条 AIMessage 时，即使工具出错，脚本也能说出预先安排的结论。

<<< @/../examples/try_deepagents.py#verify [try_deepagents.py · 核查回执与最终状态]

```text [本地运行结果]
工具 ['write_todos', 'write_file', 'read_file', 'task', 'write_todos']
证据 A17 · 已支付，10:20 仍无发放记录。规则 A1 要求等 15 分钟。
复核 超过宽限期，转人工复核。
计划 completed
```

**重现一次真实的集成失败。** 在自己的副本中临时去掉 `middleware=[TodoListMiddleware()]`，保留其余动作，在回执断言之前打印下面这行。

```python
print([(m.name, m.status) for m in receipts])
```

在上述版本与模型配置下，首尾两次 write_todos 的状态都变成 error，中间写文件、读文件和分派子任务仍然成功。查看第一条错误的 content，能发现可用工具中缺少 write_todos。恢复显式注册，再运行到断言全部通过。升级 SDK 时以实际工具列表为准，不能假定所有版本都注入同一批工具。

::: details 自测 · 把规则由 15 分钟改成 30 分钟，现有断言能查出错误吗？
不能。脚本同时把预先写好的 CHECK 当作回复和预期，能测协议与控制流，无法证明其推理正确。新增一组独立金标，分别用第 15、16、20 分钟测试 15 分钟和 30 分钟的规则，检查复核建议是否符合事实。不要让同一个生成函数同时负责出题和评分。
:::

## 什么时候值得使用这一层框架

只核对一次订单时，[固定工作流](./choice)的分支更容易审计。若任务需要跨步骤整理多份材料、按需读写长文、分派独立调查，先用本例验证工具、权限与失败分支，再决定是否让真实模型选动作。涉及长期恢复时，把[任务预算与外部回执](./harness)单独落盘。跨服务委托再读 [A2A](./a2a)。

::: details PyCharm 练习 · 让复核缺失可见
只在复核员的 Script 中把回复改为“缺少规则”，保留原先的 CHECK。第四条工具回执可能仍为 success，但核对复核内容的断言会失败。先检查 `receipts[3].content`，再设计“证据不足，转人工补充”的状态。工具执行成功和业务通过是两项独立指标。
:::

**多智能体协作模式** · [本篇目录](../catalog#multi) · [实验环境与复现](../reference#multi)

延伸阅读 · [Deep Agents 概览](https://docs.langchain.com/oss/python/deepagents/overview) · [后端选择](https://docs.langchain.com/oss/python/deepagents/backends) · [子任务](https://docs.langchain.com/oss/python/deepagents/subagents) · [LangChain 内置中间件](https://docs.langchain.com/oss/python/langchain/middleware/built-in)
