"""观察模型编号与客户端请求编号，两者属于不同的会话。"""
import json
import re

if __package__:
    from .m01_intro import query_delivery
else:
    from m01_intro import query_delivery


def forward(proposal, rpc_id, query=query_delivery):
    params = json.loads(proposal["arguments"])
    if (proposal["name"] != "query_delivery" or not isinstance(params, dict)
            or set(params) != {"order_id"} or not isinstance(params["order_id"], str)
            or not re.fullmatch(r"[A-Z][0-9]{2}", params["order_id"])):
        raise ValueError("不支持的提议")
    business_input = {"orderNo": params["order_id"]}
    result = query(business_input["orderNo"])
    if result["order_id"] != business_input["orderNo"]:
        raise ValueError("订单不符，不回填")
    # 此处用本地函数代替 MCP 往返。rpc_id 与 call_id 分开保留。
    return rpc_id, business_input, {"call_id": proposal["call_id"], "output": result["status"]}


if __name__ == "__main__":
    call = {"call_id": "c8", "name": "query_delivery", "arguments": '{"order_id":"T30"}'}
    print("固定回包会误报", "empty")
    print(*forward(call, 7))
    try:
        forward(call, 8, lambda code: query_delivery("A17"))
    except ValueError as error:
        print(error)
