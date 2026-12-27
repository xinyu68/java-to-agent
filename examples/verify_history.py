"""先启动 main_history.py 与 HistoryApplication。只读回环课堂服务的合成记录。"""
import httpx

ALICE = {"X-Demo-Key": "demo-a"}
BOB = {"X-Demo-Key": "demo-b"}


def verify(client):
    first = client.get("/tasks", headers=ALICE).raise_for_status().json()
    rows = first["items"]
    assert set(first) == {"items", "next_cursor"}
    assert all(set(row) == {"task_id", "created", "status"} for row in rows)
    assert [row["task_id"] for row in rows] == [f"{3:032x}", f"{2:032x}"]
    assert first["next_cursor"] == rows[1]["task_id"]

    params = {"cursor": first["next_cursor"]}
    last = client.get("/tasks", headers=ALICE, params=params).raise_for_status().json()
    assert [row["task_id"] for row in last["items"]] == [f"{1:032x}"]
    assert last["next_cursor"] is None
    mine = client.get("/tasks", headers=BOB).raise_for_status().json()
    assert [row["task_id"] for row in mine["items"]] == [f"{4:032x}"]
    assert client.get("/tasks", headers=BOB, params=params).status_code == 422
    assert client.get("/tasks").status_code == 401
    for params in [{"limit": "03"}, {"limit": ["1", "2"]}, {"limit": 51}, {"owner": "bob"}]:
        assert client.get("/tasks", headers=ALICE, params=params).status_code == 422
    invisible = client.get("/tasks", headers=ALICE, params={"cursor": f"{4:032x}"})
    missing = client.get("/tasks", headers=ALICE, params={"cursor": f"{99:032x}"})
    assert invisible.status_code == missing.status_code == 422
    assert invisible.content == missing.content
    return first, last, mine


if __name__ == "__main__":
    snapshots = []
    for port in (8030, 8031):
        with httpx.Client(base_url=f"http://127.0.0.1:{port}", trust_env=False, timeout=6) as api:
            snapshots.append(verify(api))
            print(port, "Alice 03 02 → 01，Bob 04，越权游标与非法参数均拒绝")
    assert snapshots[0] == snapshots[1]
    print("两端返回的三份分页结果一致")
