"""可选的独立实验。仅打开新建的本地临时目录，不连接已有服务。"""
from multiprocessing import get_context
from pathlib import Path
from tempfile import TemporaryDirectory

# region records
ROWS = [
    {"id": 1, "vector": [0.96, 0.28], "owner": "alice", "active": True},
    {"id": 2, "vector": [0.6, 0.8], "owner": "alice", "active": True},
    {"id": 3, "vector": [1.0, 0.0], "owner": "bob", "active": True},
    {"id": 4, "vector": [1.0, 0.0], "owner": "alice", "active": False},
]
# endregion records


# region lookup
def lookup(client):
    hits = client.search(
        collection_name="rules", data=[[1.0, 0.0]], limit=2,
        filter='owner == "alice" and active == true',
        output_fields=["owner", "active"],
    )[0]
    return [(int(h["id"]), round(float(h["distance"]), 2)) for h in hits]
# endregion lookup


def trial(uri, fresh):
    from pymilvus import MilvusClient

    client = MilvusClient(uri)
    try:
        if fresh:
            client.create_collection(collection_name="rules", dimension=2, metric_type="COSINE")
            client.insert(collection_name="rules", data=ROWS)
            client.flush(collection_name="rules")
        else:
            client.load_collection(collection_name="rules")
        before = lookup(client)
        print("筛选" if fresh else "重开", before)
        assert before == [(1, 0.96), (2, 0.6)]
        if not fresh:
            client.delete(collection_name="rules", ids=[1])
            after = lookup(client)
            print("删除", after)
            assert after == [(2, 0.6)]
    finally:
        client.close()


def demo():
    # 在两个独立进程中验证重开。退出后系统释放 Arrow 文件映射，再清理临时库。
    with TemporaryDirectory() as folder:
        uri = str(Path(folder) / "catalog.db")
        for fresh in (True, False):
            worker = get_context("spawn").Process(target=trial, args=(uri, fresh))
            worker.start()
            worker.join()
            if worker.exitcode != 0:
                raise RuntimeError("请检查上方 Milvus 实验错误")


if __name__ == "__main__":
    demo()
