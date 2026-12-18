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

## 自己动手

在 PyCharm 中运行 `agent_labs/a16_memory.py`。加一个 `("shop-b", "alice", "preferences")` 命名空间，在删除前跨店读取。

::: details 展开参考解法与验收结果
第二家店的同名用户应得到 None。另用新建的 `InMemoryStore()` 查询旧命名空间，结果也应为空，两次未命中的原因不同。
:::

**工作流编排与记忆管理** · [本篇目录](../catalog#agent) · [实验环境与复现](../reference#agent)

延伸阅读 · [长期记忆](https://docs.langchain.com/oss/python/langchain/long-term-memory) · [记忆模型](https://docs.langchain.com/oss/python/langgraph/memory) · [记忆的实现](https://docs.langchain.com/oss/python/langgraph/add-memory)
