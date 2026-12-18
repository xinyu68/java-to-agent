"""可选的本机临时 PostgreSQL 练习。只运行固定教学输入。"""
from pathlib import Path
from tempfile import TemporaryDirectory


def verify():
    import pgserver
    from langgraph.checkpoint.postgres import PostgresSaver
    from langgraph.types import Command

    from agent.flow import build, config, initial

    with TemporaryDirectory() as folder:
        root = Path(folder)
        server = pgserver.get_server(root / "db")
        try:
            cfg = config("pg1")
            with PostgresSaver.from_conn_string(server.get_uri()) as saver:
                saver.setup()
                flow = build(saver, root / "ticket.db")
                print(flow.invoke(initial("pg1", "alice", "A17", 20), cfg)["status"])
            with PostgresSaver.from_conn_string(server.get_uri()) as saver:
                flow = build(saver, root / "ticket.db")
                assert flow.get_state(cfg).interrupts
                print(flow.invoke(Command(resume="reject"), cfg)["status"])
        finally:
            server.cleanup()


if __name__ == "__main__":
    verify()
