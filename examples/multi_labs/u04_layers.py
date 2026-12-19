"""服务端决定身份和允许的动作，脚本只提交候选动作。"""
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Action:
    name: str
    order: str


@dataclass
class State:
    order: str
    facts: dict[str, str] = field(default_factory=dict)


def suggest(order: str) -> Action:
    return Action("query_delivery", order)


def plan(state: State, proposal: Action) -> Action:
    if proposal.order != state.order or proposal.name != "query_delivery":
        raise ValueError("rejected")
    return proposal


def query_delivery(owner: str, order: str) -> str:
    rows = {("alice", "A17"): "empty", ("bob", "B01"): "empty"}
    return rows[(owner, order)]


def execute(owner: str, state: State, proposal: Action):
    action = plan(state, proposal)
    result = query_delivery(owner, action.order)
    state.facts[action.name] = result


if __name__ == "__main__":
    state = State("A17")
    for proposal in (suggest("A17"), suggest("B01"), Action("pay", "A17")):
        try:
            execute("alice", state, proposal)
            print("accepted", state.facts)
        except ValueError as error:
            print(error, proposal)
