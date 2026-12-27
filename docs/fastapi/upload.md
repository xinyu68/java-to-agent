# 文件上传与下载

把客户端交上来的文件转成可以索引的 UTF-8 文本。第一步是明确上传边界，第二步才是解析内容。本节用内存输入复现上传，最后一章再把它接到持久化服务。

## multipart 和 JSON 走不同的解析路径

文件表单的编码名称是 `multipart/form-data`。一份正文切成若干部分，每部分都有自己的名字。这里使用[项目环境](../engineering/environment)中的 `python-multipart` 0.0.34 解析表单，FastAPI 把其中一个文件包装成 `UploadFile`。`files={"file": (...) }` 的键要对应参数名。需要同时传标题等字段时，可以使用 `Form` 参数。客户端使用 `data=` 配合 `files=`。不能让同一份请求体同时按普通 JSON 和表单来解析。

下面的脚本先从 `/sample` 取得一段固定字节，再把它作为 `note.md` 上传。`Response` 让服务直接发送附件，`.content` 读出原始字节。`await file.read(LIMIT + 1)` 最多读到上限外一字节，刚好能区分“正好装满”和“已经超限”。

<<< @/../examples/web/f12_upload.py [web/f12_upload.py]

```text
{'bytes': 8, 'chars': 4}
```

## 先看一次真正传了什么

样本是 `"# 接口"`。井号和空格各占 1 字节，两个汉字按 UTF-8 各占 3 字节，所以应当打印 `{'bytes': 8, 'chars': 4}`。`client.get("/sample").content` 拿到字节，`files=` 负责按表单格式封装。不要手工把 Content-Type 固定为 `application/json`。

客户端会自动生成分隔符。下面把随机边界缩写为 `demo`，第一行是请求头，接下来是文件部分，最后的 200 是服务器的响应状态。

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

`/sample` 返回固定的示例附件。它不会保存上传结果。后面还会用同一份输入做一次真正的上传和按编号下载。

假设三个文件的表单字段名都正确。`image.png` 即使仅有 1 字节，也会先被扩展名检查拒绝，得到 415。`note.md` 有 1025 字节时会在解码前得到 413。若它只有一个字节 `0xff`，长度检查通过，到解码时才得到 422。

::: details 同一个文件带上 UTF-8 字节序标记（BOM）后，字符数会变吗？
结果是 `{"bytes":11,"chars":4}`。BOM 占三个原始字节，`len(data)` 会计入它们。`utf-8-sig` 在解码时去除开头的 BOM，文本仍然只有四个字符。
:::

## 文件变大后，分块读还有两个陷阱

`web/f12_blocks.py` 把上限缩到 12 字节，每次只取 4 字节，恰好能看清边界。第一份文件是“接口规范”，UTF-8 编码下每个字占 3 字节。第一块读到了完整的“接”和“口”的第一个字节，若直接对每块分别 `decode`，合法文本也会报错。

`codecs.getincrementaldecoder(...)` 返回一种能记住残缺字节的解码器类，后面再跟一对括号创建实例。`while block := await file.read(4)` 先取最多 4 字节存入 `block`，再判断是否非空。`"xb"` 表示新建二进制文件，已经存在就报错。程序在临时目录里存放数据，三次分别传入完整文本、13 个字节的内容、一份缺少末尾字节的文本。

<<< @/../examples/web/f12_blocks.py [web/f12_blocks.py]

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

假设有人为了验证“原稿没有丢”，直接写 `assert download.content == raw`。把一份带 BOM 和 Windows 换行的 Markdown 交给文档柜，这条断言会失败。这个差异在进入网络之前就能用 Python 解释。`hex(" ")` 每个字节显示成两位十六进制数，`repr` 保留换行符的写法。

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

配套 `tests/test_web_foundations.py` 里，`test_text_file` 使用 pytest 创建的独立目录 `tmp_path`，由 `TestClient` 调用文档柜。`note.md` 中带标记的 `# A\r\nB` 上传后得到 201 和标题 A。下载的内容仍是 `# A\r\nB`，没有开头那三个字节。

::: details 测试节选 · 标题来自文件名还是第一行

`create_shelf` 是 `shelf.app.create_app` 在这个测试中的别名，负责在指定位置创建一个文档服务。

<<< @/../examples/tests/test_web_foundations.py#text_file [tests/test_web_foundations.py]

`shelf/routes.py` 中的 `upload` 先检查扩展名和字节数，再解码并提取标题。这里得到 A，若首行改成 `"普通段落"` 则取文件名主干 `note`。`download` 按保存的正文生成响应。如果保存时把 `\r\n` 变成 `\n`，下载只剩 5 字节，会在这里被发现。

同文件的 `test_byte_limit_includes_bom` 在 9 字节后追加 65,527 个 ASCII 字节，恰好得到 65,536，返回 201。多一个字节得到 413，列表中仍只有一条。这个限制针对文件本身，和整个表单的总字节数分开计算。
:::

## 两个 422，原因在哪里

回到第一段的 1,024 字节小接口。表单名、大小和编码的检查顺序不同。下面是同一路径下的五次结果。

| 字段与内容 | 结果 | 走到了哪一步 |
| --- | --- | --- |
| `file`，`a.md`，1,024 个 ASCII 字母 | 200，字符数 1,024 | 允许等于上限 |
| `file`，`a.md`，1,025 个 ASCII 字母 | 413 | 多读出的一个字节已证明过大 |
| `file`，`a.md`，单字节 `0xff` | 422，`detail` 是“需要 UTF-8” | 已进入路由，解码失败 |
| `document`，`a.md`，合法文本 | 422，`detail` 是错误列表 | 缺少名为 `file` 的表单项，尚未进入路由 |
| `file`，`a.png`，仅一字节 | 415 | 扩展名先被拒绝 |

下一章从[把文档保存到 SQLite](./orm)开始，解释为什么两次请求能读到同一份数据。

延伸阅读 · [文件上传](https://fastapi.tiangolo.com/zh/tutorial/request-files/) · [Python 3.12 的 UTF-8 签名处理](https://docs.python.org/3.12/library/codecs.html#encodings-and-unicode)
