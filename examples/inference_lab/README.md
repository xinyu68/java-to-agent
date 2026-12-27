# 本机推理与协议回放

在 PyCharm 打开下载包的 `document-workshop`，选择 Python 3.12，使用根目录的 `requirements.txt`。默认运行 `verify_inference.py`，临时回环服务自动关闭。它不下载权重，不读取密钥。`lab-replay` 的回答固定为“本地回放完成”，不提供 token 或计费数据。

## 可选的本机 CPU 复现

1. 另用一份解释器，在默认依赖之外安装 `onnxruntime==1.32.0`、`tokenizers==0.22.2`。本次测试使用 Windows x64、Python 3.12.13 和 NumPy 2.5.5。
2. [发布目录](https://huggingface.co/HuggingFaceTB/SmolLM2-135M-Instruct/tree/12fd25f77366fa6b3b4b768ec3050bf629380bac)的模型卡列出 Apache-2.0。按实际使用方式阅读许可。只需根目录的 `tokenizer.json`、`config.json` 和 `onnx` 内的一份 `model_int8.onnx` 或 `model_q4.onnx`。三份文件放在同一目录，文件名不改。`engine.py` 使用固定版本的校验值。只有代码与结果随包提供。
3. PyCharm 的运行配置中，将 `LAB_MODEL_DIR` 指向该目录，`LAB_VARIANT` 选 `int8` 或 `q4`。可选择直接在项目 `data/smollm2` 中放置三份文件，这时不必设置目录。先运行 `try_inference_bench.py`，它会在空闲回环端口起服务、请求、停止。缺文件、版本不一致或者请求异常都会停止，不用协议回放冒充模型结果。
4. 要保留服务才运行 `main_inference.py`，端口固定为 8040，使用同样的运行配置。另一个配置中运行 `try_local_provider.py`，设置 `LAB_PROVIDER=workshop` 和 `LAB_MODEL=lab-smol-int8` 或 `lab-smol-q4`。如果服务端选择默认回放，应使用 `LAB_MODEL=lab-replay`。停止 PyCharm 运行即可关闭。
5. `try_local_provider.py` 默认只跑内存协议样本。选择其他部署时须确认由自己管理的本机服务已就绪、模型已在本地且无外发或计费。`ollama` 使用 11434，`vllm` 使用 8000。示例不负责替第三方服务认证或安装模型。

## 2026-12-27 一次实验的逐次结果

固定版本 `12fd25f77366fa6b3b4b768ec3050bf629380bac`。ONNX Runtime 的 CPUExecutionProvider，算子内线程 2，算子间线程 1。每种规格单独启动进程，加载后先验证一次流式与一次普通回答。每组随后发 4 次，最大输出 16，贪心解码。短问题 `What is the capital of France?`，长输入在同一问题前加 96 个 `note `。提示长度含对话模板。

| 模型 | 输入 | 并发 | 四次首段 ms | 四次全程 ms | 整批输出 token/s | 单请求末帧 KV 字节 |
|---|---:|---:|---|---|---:|---:|
| lab-smol-int8 | 27 | 1 | 93.4 / 72.8 / 81 / 69.1 | 407.6 / 372 / 393.3 / 338.4 | 18.5 | 1566720 |
| lab-smol-int8 | 123 | 1 | 172.5 / 207.6 / 223.4 / 200.7 | 471.3 / 533 / 558.3 / 547 | 13.3 | 5990400 |
| lab-smol-int8 | 27 | 2 | 122.4 / 165.8 / 105.1 / 121.6 | 659.3 / 695.9 / 630.4 / 618.4 | 21.3 | 1566720 |
| lab-smol-q4 | 27 | 1 | 86.2 / 76.4 / 85.9 / 83.8 | 312.9 / 321.1 / 342.7 / 319.5 | 21.6 | 1566720 |
| lab-smol-q4 | 123 | 1 | 214.4 / 214.3 / 231.2 / 243.5 | 448.4 / 443.4 / 468.6 / 494.3 | 15.1 | 5990400 |
| lab-smol-q4 | 27 | 2 | 100.7 / 110.7 / 109 / 112.5 | 400.9 / 414.2 / 410.2 / 412.4 | 33.8 | 1566720 |

24 次计时请求均得到 `The capital of France is Paris.`。本实验按非结束 token 数计为 7，缓存最后还包含喂回去预测结束符的第 7 个 token。首段取第一段非空正文，全程到流结束。统计使用本机回环 HTTP，含解码、应用与通信，不含启动。整批吞吐按输出 token 总数除以整批墙钟秒数。单个问题、单机、每组四次的小样本仅用于解释测量方法，不证明模型通用质量或生产容量。没有测 GPU、Ollama、vLLM 和外部托管模型。
