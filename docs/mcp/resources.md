# Resources 资源开发

订单 A17 的发放记录为空，客服想在页面旁边打开“普通订单延迟规则”核对原文。如果已经知道要读哪一份资料，可以让应用通过稳定的 URI 读取它。**Resource 为可读取的内容提供地址。** 同一篇文档也可以被[第五篇的检索流程](../rag/intro)索引，两种用法可以并存。

## 先确定要不要用 Resource

| 输入 | 适合的入口 | 原因 |
|---|---|---|
| 已知条款地址 | `resources/read` | 读取指定资料 |
| 只知道“预售和普通商品有什么区别” | 搜索工具 | 根据自然语言发现相关资料 |
| A17 的当前发放状态 | 本篇的查询工具 | 根据参数执行业务查询，返回结构化状态 |

Java 项目中常用路由模板表示一组地址。MCP 也允许声明 URI 模板。`rules://orders/{topic}` 中的 topic 是待填变量。先选择 delivery 或 presale，再用完整地址读取。

## 固定资源和模板分别列举

`resources/list` 列举固定资源，`resources/templates/list` 查找模板。模板可以表达许多具体地址，调用方无须预先下载所有条款。以下代码实际登记一个固定地址和一个模板。

<<< @/../examples/mcp_labs/m09_resources.py [mcp_labs/m09_resources.py]

```text
rules://guide/index
rules://orders/{topic}
text/plain A1 普通订单允许延迟 15 分钟。
```

第一行是目录资源的 URI，第二行保留了占位符，第三行才是读取具体内容后的 MIME 类型与原文。把 `rules://orders/delivery` 改成 `rules://orders/presale`，同一模板就能返回另一份资料。

## 地址、内容与访问控制

`rules` 是这个服务约定的 URI scheme，应用通过对应的 MCP Client 读取，不需要浏览器能打开这个地址。这里使用文本内容，真实应用还可能遇到二进制内容或多个内容块。先检查结果类型和每一项的内容类型，再选择展示方式。

模板变量只映射到服务端已知的两个主题。不能把未经检查的输入直接当成本机路径。若不同租户、角色或日期能看到不同版本，每次读取都应重新确认访问范围。缓存资料时也要考虑身份隔离与版本失效。

::: details 自测 · 只调用 list_resources，为什么看不到每一篇订单条款？
这里只有目录是固定资源。模板单独列举。应用要取得实际 topic，再用具体 URI 发起读取。模板本身不等于完整的可用主题清单。
:::

::: details 面试追问 · 知识库已经能返回文档了，Resource 还能做什么？
检索工具可以返回引用地址和摘要。应用需要展示原文时，再按地址读取授权范围内的内容。若要求事后复核，引用应保留版本信息，避免最新内容覆盖历史依据。
:::

## 规则 A1 变了，要失效哪些缓存

假设 `rules://orders/delivery` 里的普通订单时限从 15 分钟调整成 20 分钟。URI、名称、模板和 MIME 类型都没有变。只重新执行资源列表查询，仍可能显示旧正文。

| 发生的变化 | 应该重新取得什么 | 哪条旧数据还可能存在 |
|---|---|---|
| 新增一个固定资源 | 固定资源目录 | 宿主自己的资源选择菜单 |
| 新增地址模板 | 资源模板目录 | 尚未识别新参数的地址生成器 |
| delivery 正文更新 | 这个 URI 对应的内容 | 其他 URI 的摘要或父级汇总 |
| 用户失去访问权 | 当前身份能看到的范围 | 旧的内容副本与已生成回答 |

新版订阅可以请求监听具体 URI。当前 Python SDK 默认按完整 URI 匹配资源更新。监听 `rules://guide/index` 不代表会收到 `rules://orders/delivery` 的变化。如果索引页含有旧时限摘要，还要让服务显式通知索引页更新，或在宿主维护从原文到派生内容的失效关系。

::: details 订阅时还没有返回正文，为什么也要检查权限？
资源地址和它的变更时间本身就可能是私有信息。SDK 默认的订阅处理不会调用你的读取函数。服务应单独限制可订阅范围，未经审核的敏感资源可以禁用通知。[服务端订阅说明](https://py.sdk.modelcontextprotocol.io/handlers/subscriptions/)给出了相应边界。
:::

## 自己动手

在 PyCharm 中运行 `mcp_labs/m09_resources.py`。保留模板不动，先打开预售规则，再改为读取固定资源 `rules://guide/index`。

::: details 展开参考解法与验收结果
第一次读取预期为 text/plain 和 A2 的发货日说明，第二次读取应显示两个可用主题。比较二者的 URI，确认固定资源没有依赖 topic 参数。
:::

**Resources、Prompts 与 MCP Client** · [本篇目录](../catalog#mcp) · [实验环境与复现](../reference#mcp)

延伸阅读 · [资源协议](https://modelcontextprotocol.io/specification/2026-07-28/server/resources) · [资源及模板](https://py.sdk.modelcontextprotocol.io/servers/resources/)
