docs = [
    {"id": 1, "title": "检索", "published": True},
    {"id": 2, "title": "草稿", "published": False},
    {"id": 3, "title": "部署", "published": True},
]
titles = [doc["title"] for doc in docs if doc["published"]]
by_id = {doc["id"]: doc["title"] for doc in docs if doc["published"]}
print(titles, by_id)
print(sum(len(title) for title in titles))
