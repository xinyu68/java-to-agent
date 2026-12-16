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

你会看到一个随机生成的 `boundary`，以及包含 `name="file"` 和 `filename="note.md"` 的表单头。后端是根据 `name` 找到参数的。把文件名换成 `new.md` 仍能通过，把字段名换成 `document` 就会在路由函数执行之前失败。

## 逐项检查边界

1. `filename` 由客户端提供。把它当显示信息，不直接拼成服务器写入路径。示例的下载名由服务器指定。
2. 一次只读取上限加一个字节。读到第 1025 个字节就能判定超限，响应 413。进入函数前 multipart 解析可能已经发生，还需要在网关等入口限制整份请求。
3. 扩展名只能表示声明的格式。再做 UTF-8 解码，错误时给 422。真实系统还需按业务校验空正文、容许的文档格式和访问权限。
4. 下载通过 `Content-Disposition` 告诉浏览器按附件处理。大文件可从受控位置用 FileResponse 返回，避免一次读入内存。

本节下载的是固定示例，练习响应头。要验证“刚上传的内容能按 ID 下载”，用最后的成品项目。

## 自己动手

分别上传 1024 字节、1025 字节和含非法 UTF-8 字节的文件，再把参数名改成 `document`。验证每种错误。

::: details 展开参考解法与验收结果
```python
for raw, status in [(b"a" * 1024, 200), (b"a" * 1025, 413), (b"\xff", 422)]:
    assert client.post("/upload", files={"file": ("a.md", raw)}).status_code == status
```

参数名写错也会返回 422，但此时 `detail` 是包含缺失字段位置的数组。解码失败则是路由主动抛出的说明文本。
:::

延伸阅读 · [文件上传](https://fastapi.tiangolo.com/zh/tutorial/request-files/)
