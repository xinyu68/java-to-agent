from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from agent_native import model_policy
from try_agent import selector


@pytest.mark.parametrize("factory", [selector, model_policy])
@pytest.mark.parametrize("status,arguments,kind", [
    ("incomplete", "{}", "function_call"),
    ("completed", "{", "function_call"),
    ("completed", '{"owner":"alice"}', "function_call"),
    ("completed", "{}", "refusal"),
    ("completed", "{}", "duplicate"),
])
def test_no_unverified_action(factory, status, arguments, kind):
    client = Mock()
    call = SimpleNamespace(type="function_call", name="query_payment", arguments=arguments)
    output = [call]
    if kind == "refusal":
        output.insert(0, SimpleNamespace(type="message", content=[SimpleNamespace(type="refusal")]))
    if kind == "duplicate":
        output.append(call)
    client.responses.create.return_value = SimpleNamespace(status=status, output=output)
    select = factory(client, "offline")
    assert select(["query_payment", "query_delivery"], {"query_order": "普通"}) == "stop"


def test_sdk_replay():
    from try_agent_failures import select

    assert select("ok") == "query_payment"
    for case in ("partial", "broken", "extra", "wrong"):
        assert select(case) == "stop"
