import json

# 三个片段分别模拟模型提议、MCP 方法参数和课堂业务 API 的函数入参。
proposal = {
    "call_id": "c7",
    "name": "query_delivery",
    "arguments": '{"order_id":"A17"}',
}
params = {"name": proposal["name"], "arguments": json.loads(proposal["arguments"])}
print("方法参数", params)

if params["name"] != "query_delivery":
    raise ValueError("不支持的工具")
business_input = {"orderNo": params["arguments"]["order_id"]}
print("业务入参", business_input)

# 假定业务系统明确返回查询成功、发放记录为空。
outcome = {"order_id": business_input["orderNo"], "status": "empty"}
print("回填关联", proposal["call_id"], outcome["status"])
