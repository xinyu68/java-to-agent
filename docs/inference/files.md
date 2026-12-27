# 读懂权重、分词器与对话模板

假设交付包里只有一个 `model_int8.onnx`，服务就能正确回答对话吗？计算图知道如何处理整数编号，却不知道中文或英文应该怎么拆，也不知道消息在哪一行结束。要让请求语义和模型训练时对齐，需要把几份文件配成一套。

## 每份文件回答一个问题

| 发布文件 | 它提供的信息 | 用错可能出现的现象 |
|---|---|---|
| `config.json` | 层数、头数、停止编号和上下文配置 | 缓存形状不符，或本该结束却继续生成 |
| `tokenizer.json` | 字符串与 token 编号的映射、解码规则 | 相同文本变成另一串编号 |
| `tokenizer_config.json` | 发布方约定的消息模板和特殊标记 | 把用户消息继续当成待续写的普通文本 |
| `onnx/model_int8.onnx` 或 `onnx/model_q4.onnx` | 预先导好的计算图与参数 | 加载算子失败、资源占用与预期不符 |

本例只实现一条系统消息加一条用户消息的模板，已经按发布方配置写进 `engine.py`。因此本机运行只需配置、分词器和一份计算图，共三个文件。通用加载器应读取对应模型模板，不能照搬这个模型的控制标记。Hugging Face 还有常见的 safetensors 权重和分片索引，读取方式与这个 ONNX 导出不同，见[模型加载说明](https://huggingface.co/docs/transformers/en/models)。

## 模板里多出来的文字从哪里来

<<< @/../examples/inference_lab/engine.py#tokenize [inference_lab/engine.py · Local.encode]

`self.tokenizer.encode(...)` 把拼好的提示变成整数列表。`add_special_tokens=False` 表示这次已经由代码放入约定的控制标记。课堂入口只接收单条普通问题，拒绝用户传入模板控制前缀。这个简单规则不能替代真实应用中的权限检查。

```text [发给分词器的文本，换行属于模板]
<|im_start|>system
Answer in one short sentence.<|im_end|>
<|im_start|>user
What is the capital of France?<|im_end|>
<|im_start|>assistant
```

用户只看到最后一个问句，推理服务却处理了整段。算上下文预算时还要留给输出、工具描述和检索片段。用输入框中的字符数替代完整的 token 数，短问题也可能估错。

## 可选复现 · 在 PyCharm 准备一套文件

1. 在[发布方模型卡](https://huggingface.co/HuggingFaceTB/SmolLM2-135M-Instruct)核对用途和 Apache-2.0 许可。本次锁定 [12fd25f 发布目录](https://huggingface.co/HuggingFaceTB/SmolLM2-135M-Instruct/tree/12fd25f77366fa6b3b4b768ec3050bf629380bac)，配套包不含权重。
2. 从根目录取 `config.json`、`tokenizer.json`，再从 [onnx 目录](https://huggingface.co/HuggingFaceTB/SmolLM2-135M-Instruct/tree/12fd25f77366fa6b3b4b768ec3050bf629380bac/onnx)选择 `model_int8.onnx` 或 `model_q4.onnx`。三个文件平放在同一个目录，保留文件名。要比较两种导出才需要两份权重。
3. 在项目惯用的 Python 3.12 环境之外，可以复制一份独立解释器配置。先按下载包的 `requirements.txt` 安装基础依赖，再通过 PyCharm 的 Python Packages 安装 `onnxruntime` 1.32.0 和 `tokenizers` 0.22.2。
4. 打开 `try_inference_bench.py` 的运行配置。`LAB_MODEL_DIR` 选择刚才的文件夹，`LAB_VARIANT` 填 `int8` 或 `q4`。也可以把文件放在项目下的 `data/smollm2`，省略目录变量。
5. 直接运行。默认用 CPU，脚本先校验文件再启动临时回环服务。正常时打印三组结果并自动关闭。没有权重只想看协议时，运行 `verify_inference.py`。

如果文件名看似正确却校验不通过，检查下载的是模型文件还是仓库展示页、版本是否一致。版本检查失败会停止，不能删掉校验后把结果继续填进原版本的表格里。

**理解模型与推理 · 02 / 8** · [本篇目录](../catalog#inference) · [运行与复现](../reference#inference) · [下载示例工程](/workshop.zip)
