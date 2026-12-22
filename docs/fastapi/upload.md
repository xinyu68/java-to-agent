# 文件上传与下载

把客户端交上来的文件转成可以索引的 UTF-8 文本。第一步是明确上传边界，第二步才是解析内容。本节用内存输入复现上传，最后一章再把它接到持久化服务。

## multipart 和 JSON 走不同的解析路径

`UploadFile` 从 multipart 表单取文件。`files={"file": (...) }` 的键要对应参数名。需要同时传标题等字段时，可以使用 `Form` 参数。客户端使用 `data=` 配合 `files=`。不能让同一份请求体同时按普通 JSON 和表单来解析。

<<< @/../examples/web/f12_upload.py [web/f12_upload.py]

## 先看一次真正传了什么

样本是 `"# 接口"`。井号和空格各占 1 字节，两个汉字按 UTF-8 各占 3 字节，所以应当打印 `{'bytes': 8, 'chars': 4}`。`client.get("/sample").content` 拿到字节，`files=` 负责按表单格式封装。不要手工把 Content-Type 固定为 `application/json`。

在 `print(result.json())` 前面加以下三行，对照请求头和发送的内容。只在这个公开样本上打印请求体。

```python
print(result.request.headers["content-type"])
print(result.request.content.decode("utf-8"))
print(result.status_code)
```

将随机的边界字符串缩写为 `demo`，保留和字段绑定有关的部分，三处打印可以这样读。

```text
multipart/form-data; boundary=demo
--demo
Content-Disposition: form-data; name="file"; filename="note.md"
Content-Type: text/markdown

# 接口
--demo--

200
```

请求头中的 `boundary` 告诉解析器如何切分各个表单项。文件类型由客户端推断，可能因平台而异。后端根据 `name` 找到参数。把文件名换成 `new.md` 仍能通过，把字段名换成 `document` 就会在路由函数执行之前失败。

## 逐项检查边界

1. `filename` 由客户端提供。把它当显示信息，不直接拼成服务器写入路径。示例的下载名由服务器指定。
2. 一次只读取上限加一个字节。读到第 1025 个字节就能判定超限，响应 413。进入函数前 multipart 解析可能已经发生，还需要在网关等入口限制整份请求。
3. 扩展名只能表示声明的格式。再做 UTF-8 解码，错误时给 422。真实系统还需按业务校验空正文、容许的文档格式和访问权限。
4. 下载通过 `Content-Disposition` 告诉浏览器按附件处理。大文件可从受控位置用 FileResponse 返回，避免一次读入内存。

`/sample` 返回固定示例，练习响应头。它不会保存上传结果。后面还会用同一份输入做一次真正的上传和按编号下载。

假设三个文件的表单字段名都正确。`image.png` 即使仅有 1 字节，也会先被扩展名检查拒绝，得到 415。`note.md` 有 1025 字节时会在解码前得到 413。若它只有一个字节 `0xff`，长度检查通过，到解码时才得到 422。

::: details 自测 · 若在样本最前面加 UTF-8 BOM，bytes 和 chars 分别变成多少？
结果是 `{"bytes":11,"chars":4}`。BOM 占三个原始字节，`len(data)` 会计入它们。`utf-8-sig` 在解码时去除开头的 BOM，文本仍然只有四个字符。
:::

## 文件变大后，分块读还有两个陷阱

运行 `web/f12_blocks.py`。把上限缩到 12 字节，每次只取 4 字节，恰好能看清边界。第一份文件是“接口规范”，UTF-8 编码下每个字占 3 字节。第一块读到了完整的“接”和“口”的第一个字节，若直接对每块分别 `decode`，合法文本也会报错。

<<< @/../examples/web/f12_blocks.py#read [web/f12_blocks.py]

```text
200 {'bytes': 12, 'chars': 4}
413 {'detail': '超过 12 字节'}
422 {'detail': '编码不完整'}
```

增量解码器保留上一块未完成的字节，文件结束时的 `final=True` 负责拒绝截断字符。容量按实际读取字节累加，先检查再写。服务生成临时名，原文件名不会成为存储路径。这里的目标只是检查文件，三种结果都删除临时文件，脚本逐次断言目录为空。

::: details 换成 1 GB 上传，增大阈值就够了吗？
进入路由前 multipart 解析已经可能消耗临时磁盘。代理先限整个请求体大小，应用再限制单文件、文件数量和租户配额，同时监控临时目录容量。请求体还含表单与分隔符，不能简单照抄单文件上限。

示例同步写入的文件最多 12 字节。大文件应把阻塞写入移出事件循环，必要时使用支持分段上传的对象存储。成功时再发布完整文件，失败、取消时清除临时对象，还要给进程崩溃遗留的分片设置过期清理策略。
:::

## 上传 9 个字节，为什么只下载了 6 个

假设有人为了验证“原稿没有丢”，直接写 `assert download.content == raw`。把一份带 BOM 和 Windows 换行的 Markdown 交给文档柜，这条断言会失败。先在 PyCharm 新建一个空文件，只用 Python 就能定位差异。

```python
raw = "# A\r\nB".encode("utf-8-sig")
text = raw.decode("utf-8-sig")
title = text.partition("\n")[0].strip()[2:].strip()
download = text.encode("utf-8")
print(len(raw), raw.hex(" "))
print(title, repr(text))
print(len(download), download.hex(" "))
```

```text
9 ef bb bf 23 20 41 0d 0a 42
A '# A\r\nB'
6 23 20 41 0d 0a 42
```

1. `ef bb bf` 是 UTF-8 签名 BOM。`utf-8-sig` 解码时跳过开头的签名。剩余 6 个字节里仍有 `0d 0a`，对应 `\r\n`。
2. 上面的取标题表达式只演示首行是 `# A` 的情形。`partition("\n")` 留下 `"# A\r"`，`strip()` 去掉尾部回车，再去掉 `# ` 得到标题 A。这一步产生了新字符串，完整正文仍含第一行和原来的换行。
3. 服务保存解码后的文本。下载采用普通 UTF-8 编码，开头不额外写入签名。若需求是逐字节恢复上传原件，就需保留原始字节，并另存用于检索的文本。

### 让测试真的读回刚上传的那条记录

| 要检查的约定 | `f12_upload.py` | 基础服务 `shelf/routes.py` |
|---|---|---|
| 上传 | `POST /upload`，统计长度 | `POST /documents/upload`，写入临时数据库并返回 201 |
| 单文件上限 | 1,024 字节 | 65,536 字节，包含 BOM |
| 下载 | `GET /sample` 固定内容 | `GET /documents/{id}/download` 按所有者和编号读取 |
| 请求身份 | 无 | `Authorization: Bearer demo-a` 为 Alice 的课堂身份 |

从任意目录读入文本时，`read_text` 的换行转换可能让两份不同的字节序列看上去相同。这里直接构造字节，比较下载响应的 `.content`。Java 中也可以先用字节数组断言，再用字符集解码检查标题。

在 PyCharm 打开解压后的配套工程根目录，找到 `tests/test_web_foundations.py`。先在 `test_text_file` 中给 `record = result.json()` 和 `download = api.get(url)` 打断点，右键测试函数选择 **Debug**。`tmp_path` 是 pytest 创建的独立目录，`TestClient` 直接调用本机应用。无需启动 HTTP 端口。

::: details 先预测标题是 note 还是 A，再看测试
需要 `from fastapi.testclient import TestClient` 和 `from shelf.app import create_app as create_shelf`。把以下内容放入测试文件即可复跑。

<<< @/../examples/tests/test_web_foundations.py#text_file [tests/test_web_foundations.py]

`shelf/routes.py` 中的 `upload` 先检查扩展名和字节数，再解码并提取标题。这里得到 A，若首行改成 `"普通段落"` 则取文件名主干 `note`。`download` 按保存的正文生成响应。把下载断言里的 `\r\n` 改成 `\n`，测试应该失败。这样就能捕捉换行被悄悄替换的错误。

再运行同文件里的 `test_byte_limit_includes_bom`。在这 9 个字节后面补 65,527 个 ASCII 字节，恰好得到 65,536，返回 201。多加一个字节返回 413，列表仍只有一条记录。这个限制针对文件本身，和整个表单的总字节数分开计算。
:::

## 自己动手

在 PyCharm 运行 `f12_upload.py`，先观察一次请求体。然后用 `b"a" * 1024` 等字节串替换 `data`，将原来针对 8 字节的断言改为核对状态码。

分别上传 1024 字节、1025 字节和含非法 UTF-8 字节的文件，再把参数名改成 `document`。验证每种错误。

::: details 展开参考解法与验收结果
```python
for raw, status in [(b"a" * 1024, 200), (b"a" * 1025, 413), (b"\xff", 422)]:
    assert client.post("/upload", files={"file": ("a.md", raw)}).status_code == status
```

参数名写错也会返回 422，但此时 `detail` 是包含缺失字段位置的数组。解码失败则是路由主动抛出的说明文本。
:::

延伸阅读 · [文件上传](https://fastapi.tiangolo.com/zh/tutorial/request-files/) · [Python 3.12 的 UTF-8 签名处理](https://docs.python.org/3.12/library/codecs.html#encodings-and-unicode)
