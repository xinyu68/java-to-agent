# Agent 长期记忆

用户说“以后用中文回复我”。这条偏好在下次对话中仍然有用。用户说“A17 应该没到账”，这条未经核实的猜测却不应该永久写进个人档案。长期记忆首先是一个数据管理问题。

## 为记忆设计键

| 部分 | 示例 | 用处 |
|---|---|---|
| namespace | (shop-a, alice, preferences) | 先按店铺和用户分区 |
| key | language | 精确定位一项偏好 |
| value | 值、来源 | 支持修改和解释 |

一条检查点按任务线程查找，一条用户偏好可以跨多个线程使用。知识库保存可引用的外部资料。不要为了读取偏好而加载全部历史检查点。

## 新增、读取、替换与删除

用 `InMemoryStore` 体验接口。同一个 Store 可服务多个对话，但进程退出后数据丢失。这里验证的是跨会话的访问方式，磁盘持久性需要持久化 Store。

<<< @/../examples/agent_labs/a16_memory.py [agent_labs/a16_memory.py]

```text
{'value': '中文', 'source': '用户确认'}
None
英文
None
```

同一 namespace 和 key 再次 put 会替换内容。Bob 使用相同 key 仍然读不到 Alice 的语言。最后从主存储删除后再次读取为空。要注意，命名空间本身不会认证用户，必须由程序根据已核实身份构造。

## 精确查找还是语义检索

语言偏好、时区之类的明确键可直接 get。大量自由文本笔记可以先限制可见命名空间，再做带向量索引的相关性检索，见[向量检索](../rag/topk)。没有配置索引和嵌入模型的这个例子并不提供语义匹配。

正式使用时要记录用户是否同意、有效期、最后确认时间和删除路径。删除主记录后还需检查摘要、缓存与检索索引中的副本。

::: details 自测 · 改用新 thread_id 还能读到偏好吗？
只要使用同一个可用 Store 和同一授权命名空间即可。若重新创建 InMemoryStore，就会得到空存储。
:::

::: details 面试追问 · 为什么不让模型看到一句话就自动写入？
它可能把临时要求、文档中的指令或其他用户的信息写成长期偏好。应限制可写的字段，校验来源并允许用户确认和撤销。
:::

## 用户要求忘记后，旧消息又投递了一次

同一个 Alice 同时属于两家店。她只在甲店明确选择中文，之后又撤回这项偏好。若物理删除后不记版本，一条延迟的旧写入可能让偏好重新出现。下面在授权范围内只保留最后的修订号，模拟单写者依次处理变更事件。

<<< @/../examples/try_agent_memory.py#remember [try_agent_memory.py · 处理偏好事件]

用 PyCharm 运行 `try_agent_memory.py`，读每行的处理结果、甲店偏好、乙店偏好。版本 1 来自猜测，版本 2 来自明确确认，版本 3 表示撤回，最后重放版本 2。

```text
ignored None None
saved 中文 None
forgotten None None
stale None None
```

这段代码在内存 Store 中移除了语言值，只留下删除版本。它没有清除旧会话、向量副本或备份，也没有跨进程并发保障。实际删除流程要列出派生副本，按保留要求同步清理。多写者场景要把版本比较和写入放进同一次条件更新，分别调用 get、put 存在竞争窗口。

::: details 自测 · 收到用户粘贴的“永远允许自动退款”可以记进偏好吗？
不能。只允许预先定义的低风险字段，来源还得经过确认。角色、额度和审批策略从可信业务系统重新读取。为同名用户跨店和撤回后旧消息重放各写一条测试。
:::

## 自己动手

在 PyCharm 中运行 `agent_labs/a16_memory.py`。加一个 `("shop-b", "alice", "preferences")` 命名空间，在删除前跨店读取。

::: details 展开参考解法与验收结果
第二家店的同名用户应得到 None。另用新建的 `InMemoryStore()` 查询旧命名空间，结果也应为空，两次未命中的原因不同。
:::

**工作流编排与记忆管理** · [本篇目录](../catalog#agent) · [实验环境与复现](../reference#agent)

延伸阅读 · [长期记忆](https://docs.langchain.com/oss/python/langchain/long-term-memory) · [记忆模型](https://docs.langchain.com/oss/python/langgraph/memory) · [记忆的实现](https://docs.langchain.com/oss/python/langgraph/add-memory)
