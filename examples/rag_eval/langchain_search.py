"""把检索器适配到 100 题评测，保持业务 ID 和同分排序不变。"""
from langchain_core.documents import Document
from langchain_core.retrievers import BaseRetriever

from rag.core import Chunk

from .pipeline import lexical


# region search
class ScopedRetriever(BaseRetriever):
    records: list[Chunk]
    limit: int

    def _get_relevant_documents(self, query: str) -> list[Document]:
        docs = {row.key: row for row in self.records}
        keys = lexical(query, self.records, self.limit)
        return [Document(page_content=docs[k].body,
                         metadata={"id": k, "title": docs[k].title, "start_index": 0}) for k in keys]


def search(query, records, k):
    retriever = ScopedRetriever(records=records, limit=k)
    return [d.metadata["id"] for d in retriever.invoke(query)]
# endregion search
