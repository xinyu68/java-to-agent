# 接口测试与依赖替换

接口测试需要稳定地模拟身份和文档来源。用依赖替换隔离外部服务，保留 FastAPI 真实的路由、解析和序列化流程。

## 测试替换的是函数对象

右键 `web/test_f19_api.py` 选 **Run pytest**。测试客户端直接把请求交给应用，无需启动 Uvicorn，也不会占用 8000 端口。

<<< @/../examples/web/test_f19_api.py [web/test_f19_api.py]

字典 `app.dependency_overrides` 的键必须是传给 `Depends` 的同一个函数对象。替换函数可以有自己的参数，本例直接返回测试数据。夹具的 `yield` 把客户端借给测试，`finally` 保证即使断言失败也能恢复现场。

## 应该在哪一层测什么

| 层次 | 典型用例 | 看什么 |
|---|---|---|
| 纯函数 | 标题清理、字段映射 | 输入输出和异常 |
| 接口层 | 路径编号非法、无权限 | 状态码和 JSON 字段 |
| 数据库集成 | 第二次写入冲突 | 事务有没有完整回滚 |
| 完整流程 | 上传 → 检索 → 下载 → 删除 | 多步之间的数据一致性 |

在 PyCharm 里选择项目根目录运行 pytest，默认会收集 `tests`、`engineering` 和 `web` 中的用例。原始工程一共 23 条，其中本章 3 条。最终工程另有一组只使用临时数据库的接口测试，见下一章。

## 自己动手

再写一个不使用夹具的测试，确认正常依赖返回空字典。先单独运行，再运行整个文件。

::: details 展开参考解法与验收结果
```python
def test_real_dependency():
    with TestClient(app) as original:
        assert original.get("/documents/7").status_code == 404
```

追加在原用例之后，即使前面成功读出了 7，这条也应该返回 404。如果只在整组测试中失败，优先排查前一条测试留下的全局状态。
:::

延伸阅读 · [依赖覆盖](https://fastapi.tiangolo.com/advanced/testing-dependencies/) · [接口测试](https://fastapi.tiangolo.com/zh/tutorial/testing/)
