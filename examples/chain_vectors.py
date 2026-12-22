"""可选实验。先准备本地模型，再运行此文件。"""
from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from langchain_core.vectorstores import InMemoryVectorStore

from rag.cases import CASES, DAY, DOCS
from rag.core import visible
from rag.neural import Models


class LocalEmbeddings(Embeddings):
    def __init__(self, models):
        self.models = models

    def embed_documents(self, texts):
        return self.models.encode(texts).tolist()

    def embed_query(self, text):
        return self.models.encode([text], query=True)[0].tolist()


def top_three(models):
    rows = visible(DOCS, "alice", DAY)
    store = InMemoryVectorStore(LocalEmbeddings(models))
    store.add_documents([Document(page_content=c.text,
                                  metadata={"id": c.key, "title": c.title, "start_index": 0})
                         for c in rows])
    retriever = store.as_retriever(search_kwargs={"k": 3})
    return [doc.metadata["id"] for doc in retriever.invoke(CASES[2][0])]


if __name__ == "__main__":
    print(top_three(Models()))
