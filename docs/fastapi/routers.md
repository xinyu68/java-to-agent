# APIRouter 与业务分层

项目只有两个接口时，所有内容堆在 `main.py` 里还能管理。接下来要加入文档、查询、下载三个方向，先让路径和业务逻辑各有位置。

## 先认识一条调用链

```text
应用 app → 路由 router → 业务 filter_titles → 数据集合
```

<<< @/../examples/web/f09_routers.py [web/f09_routers.py]

`APIRouter(prefix="/documents")` 把同一资源的路由组织到一起。`include_router(..., prefix="/v1")` 再加 API 版本。最终地址由应用前缀、资源前缀和操作路径拼接而成。`tags` 只用于文档分组，不会改变 URL。

## 拆成多文件时如何决定方向

- `main.py` 只组装应用和启动入口。
- `routes.py` 负责请求参数、调用服务和映射响应。
- `service.py` 接受业务值，返回结果或抛领域异常。这里的 `filter_titles` 可以直接写单元测试。
- `repository.py` 在确实需要隔离 SQL 细节时再引入。简单查询不必为每张表复制一套 Java 接口和实现类。

先声明路由，再调用 `include_router`。如果文件互相导入，检查路由模块是否又去导入了顶层 `app`。只在路由模块导出 `router` 就能解除这种依赖。

## 自己动手

增加 `GET /v1/documents/count`，返回 2。把列表提成供两个接口读的同一个数据源。

::: details 展开参考解法与验收结果
先定义 `titles = ["API 指南", "日志"]`，查询函数改用它。然后在 `include_router` 之前写出以下函数。

```python
@router.get("/count")
def count():
    return {"total": len(titles)}
```

测试 `client.get("/v1/documents/count").json()["total"] == 2`。
:::

延伸阅读 · [大型应用的多文件结构](https://fastapi.tiangolo.com/zh/tutorial/bigger-applications/)
