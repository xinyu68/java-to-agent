# 用 Pydantic 校验模型结果

接收到了格式完美的结果，里面却写着“每页默认 100 条”。如何在显示给用户之前识别这个问题？先限定任务只返回原文里的一条完整规定。

## 把失败分成三层

第一层检查外部调用。若有拒答内容、连接异常或生成不完整，就不要把结果当作常规业务对象。第二层检查 JSON、类型和字段间约束。第三层用本次实际可见的文档核对来源。每层的处置策略都不同。

## 把反例喂给同一段程序

这里把句号作为教学数据的分隔符。`model_validator(mode="after")` 会在字段都通过校验后运行，所以不必在它里面再次解析布尔值。

<<< @/../examples/labs/l10_validation.py#basic [labs/l10_validation.py]

```text
字段冲突
缺少原文
可定位
```

第一个样本在 Pydantic 内失败。第二个样本通过了模型校验，在证据检查时失败。第三个样本只证明原文存在。用户如果问“默认页大小”，这句话仍然没有答到问题。

## 什么时候值得重新请求

| 观测结果 | 建议处理 |
|---|---|
| SDK 返回拒答项目 | 展示可用的拒答说明，停止该分支 |
| 输出因预算耗尽被截断 | 先减少任务范围或重新核算预算 |
| Schema 不受支持 | 修改请求定义，原样重试仍会失败 |
| 结构正确但没有原句 | 先查文档版本与被截掉的上下文，保留失败样本 |
| 证据存在但回答偏题 | 放进语义评测，不能只统计解析成功率 |

Java 的 Bean Validation 可以约束 DTO，但“这条引用来自当前用户本次读取的版本”属于服务层要核实的条件。把外部 IO 留在服务层，纯校验器就容易写单元测试。捕获校验异常时只记录字段路径与错误类型，直接打印整个异常可能包含用户原文。

::: details 自测 · 是否可以自动将找不到的引文换成最相似的一句？
不宜静默替换。它可能改变原意。可以返回资料不足，或将候选明确标注为待核对结果，交给单独的证据验证环节。
:::

::: details 面试追问 · 为什么服务端字段校验没有捕捉到虚假引用？
举一个能通过类型校验的伪造原句。说明检查发生在得到本次授权文档之后，记录文档版本和证据位置，再区分引用存在与结论受支持这两项指标。
:::

## 给一个结构合法的错误写测试

`found=true` 配 `quote=null` 通过了各字段的类型检查。把跨字段约束放进模型，把“是否属于本次可见文档”留在拿得到可信原文的服务层。两层失败分别写测试，避免捕获所有异常后统统提示“模型拒答”。

```python [可独立运行]
from pydantic import BaseModel, ConfigDict, model_validator

class Finding(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", str_strip_whitespace=True)
    found: bool
    quote: str | None

    @model_validator(mode="after")
    def check_pair(self):
        if self.quote == "" or self.found != (self.quote is not None):
            raise ValueError("引用和命中标记不一致")
        return self

item = Finding.model_validate({"found": True, "quote": "支持分页。"})
source = "旧版支持分页。新版不支持分页。"
print(item.quote in source)
```

输出 True。这里出现了更隐蔽的问题，“不支持分页。”也包含同一子串。若问题指定新版，先定位有效版本，再要求引用覆盖完整句子并核对否定词。把输入改成只含新版，观察子串检查仍然通过。`model_validator` 的 Python 代码不会自动变成远端 Schema 里的跨字段约束。

## 引用完整，也可能答的是另一个版本

回到[本篇第一道题](./architecture)。“旧版允许导出。新版禁止导出。”中，旧版整句逐字正确，仍不能用来说明新版。由服务端先把可读原文按版本分组。练习里手工划分完整句，调用方指定要查的版本和问题类型，候选只能提交 `Finding`。

在上面 `Finding` 类之后，写 `verify(sources, version, topic, result)`。先拦截未命中，再检查选定版本的句集，最后确认这个句子能回答当前小问。试着把第三列盖住自己判一次。

| 问题 | 候选 | 结果 |
|---|---|---|
| 新版能否导出 | 旧版允许导出。 | 版本不符 |
| 新版能否导出 | 允许导出 | 引文不完整 |
| 新版能否导出 | 新版禁止导出。 | 禁止 |
| 新版导出上限 | 新版禁止导出。 | 资料不足 |

::: details 对照实现 · 来源检查与问题检查分开打断点
<<< @/../examples/labs/l10_validation.py#verify [verify.py · 沿用本章带校验器的 Finding]

前两项在 `quote not in ...` 一起拦住，对外都返回“引文或版本不符”。最后两项引文完全相同，只有上限题在 `topic` 处分流。禁止操作不能推出某个数值上限，更不能擅自写成 0。
:::

本题用两条固定句式演示判断顺序。开放文本需要保留文档 ID、版本、段落或位置，确保引用可以从已授权原文还原。多个句子相互矛盾时应保留冲突供复核。Pydantic 的校验器能检查字段关系，无法代替来源查询和事实判断。

## 自己动手

在 PyCharm 中运行 `labs/l10_validation.py`。加入“未找到却带引文”和“命中但全是空白”两个输入，再加一个合法的未命中。

::: details 展开参考解法与验收结果
分别构造 `Finding(found=False, quote="有")`、`Finding(found=True, quote="  ")` 和 `Finding(found=False, quote=None)`。前两项应抛 ValidationError，最后一项正常返回。处理未命中时先判断 found，避免把 null 当成缺失的引用。
:::

**结构化输出与工具调用** · [本篇目录](../catalog#llm) · [环境与验证说明](../reference#versions)

延伸阅读 · [Pydantic 校验器](https://docs.pydantic.dev/latest/concepts/validators/) · [Pydantic 严格模式](https://docs.pydantic.dev/latest/concepts/strict_mode/) · [结构化输出](https://developers.openai.com/api/docs/guides/structured-outputs)
