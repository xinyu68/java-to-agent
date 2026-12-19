import tomllib

example = """
[mcp_servers.delivery_lab]
url = "http://127.0.0.1:8765/mcp"
enabled_tools = ["query_delivery"]
"""


def check(config):
    spec = tomllib.loads(config)["mcp_servers"]["delivery_lab"]
    if ("url" in spec) == ("command" in spec):
        raise ValueError("请在 URL 与启动命令中选一个")
    return ("http" if "url" in spec else "stdio"), spec["enabled_tools"]


if __name__ == "__main__":
    print(check(example))
    try:
        check(example + 'command = "python"')
    except ValueError as error:
        print(error)
