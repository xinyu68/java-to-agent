"""使用 LangChain 的文档、切分器、检索器和 Runnable 重放同一条问题。"""
from langchain_core.documents import Document
from langchain_core.retrievers import BaseRetriever
from langchain_core.runnables import RunnableLambda
from langchain_text_splitters import RecursiveCharacterTextSplitter

from rag.cases import DAY, DOCS
from rag.core import Chunk, bm25, ordered, visible


class LocalRetriever(BaseRetriever):
    docs: list[Document]

    def _get_relevant_documents(self, query: str) -> list[Document]:
        chunks = [Chunk(str(i), d.metadata["title"], d.page_content)
                  for i, d in enumerate(self.docs)]
        return [self.docs[int(key)] for key in ordered(bm25(query, chunks), 3)]


def fragments(query, records, owner):
    rows = visible(records, owner, DAY)
    docs = [Document(page_content=c.body, metadata={"id": c.key, "title": c.title})
            for c in rows]
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=100, chunk_overlap=10, add_start_index=True,
        separators=["\n", "。", "，", ""],
    )
    search = LocalRetriever(docs=splitter.split_documents(docs))
    return search.invoke(query)


def lookup(query):
    search = RunnableLambda(lambda q: fragments(q, DOCS, "alice"))
    ids = RunnableLambda(lambda ds: [d.metadata["id"] for d in ds])
    return (search | ids).invoke(query)


if __name__ == "__main__":
    print(lookup("E10086"))
