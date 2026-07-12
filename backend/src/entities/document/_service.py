from datetime import datetime

from fastapi import BackgroundTasks
from loguru import logger

from src.utils.llm import generate_answer
from ..base import BaseService
from ..chunks._service import ChunkService
from ._model import Document
from ._repository import DocumentRepository


class DocumentService(BaseService):
    def __init__(self):
        super().__init__(DocumentRepository)
        self.chunk_service = ChunkService()

    async def ingest(
        self,
        title: str,
        content: str,
        url: str | None = None,
        background_tasks: BackgroundTasks | None = None,
    ) -> dict:
        doc = Document(
            title=title,
            content=content,
            url=url,
            status="processing",
            processing_started_at=datetime.utcnow(),
        )
        created = await self.repository.create(doc)
        logger.info(f"Saved document '{title}' with id {created.id}, status=processing")

        if background_tasks:
            background_tasks.add_task(
                self.chunk_service.process_chunks, created.id, title, content
            )
        else:
            await self.chunk_service.process_chunks(created.id, title, content)

        return {
            "id": created.id,
            "title": title,
            "status": "processing",
            "message": "Document received, chunking in background",
        }

    async def delete(self, id: int):
        await self.chunk_service.cleanup_orphaned_document_resources(id)
        return await super().delete(id=id)

    async def bm25_search(self, q: str, top_k: int = 20) -> list[dict]:
        results = await self.chunk_service.bm25_search(q, top_k=top_k)
        return await self.chunk_service._add_document_names(results)

    async def dense_search(self, q: str, top_k: int = 20) -> list[dict]:
        results = await self.chunk_service.dense_search(q, top_k=top_k)
        return await self.chunk_service._add_document_names(results)

    async def hybrid_search(self, q: str, top_k: int = 5) -> list[dict]:
        results = await self.chunk_service.hybrid_search(q, top_k=top_k)
        return await self.chunk_service._add_document_names(results)

    async def reranked_search(self, q: str, top_k: int = 5) -> list[dict]:
        results = await self.chunk_service.reranked_search(q, top_k=top_k)
        return await self.chunk_service._add_document_names(results)

    async def compare_search(self, q: str, top_k: int = 5) -> dict:
        import asyncio
        bm25, dense, hybrid, reranked = await asyncio.gather(
            self.bm25_search(q, top_k=top_k),
            self.dense_search(q, top_k=top_k),
            self.hybrid_search(q, top_k=top_k),
            self.reranked_search(q, top_k=top_k),
        )
        return {
            "bm25": bm25,
            "dense": dense,
            "hybrid": hybrid,
            "reranked": reranked,
        }

    async def get_status(self, document_id: int) -> dict:
        doc = await self.repository.get(document_id)
        if not doc:
            return {"document_id": document_id, "status": "not_found"}
        return {
            "document_id": document_id,
            "status": doc.status,
            "failure_reason": doc.failure_reason,
            "processing_started_at": doc.processing_started_at,
            "processing_completed_at": doc.processing_completed_at,
        }

    async def get_chunks(self, document_id: int) -> list[dict]:
        chunks = await self.chunk_service.list_by_document(document_id)
        return [
            {
                "id": chunk.id,
                "document_id": chunk.document_id,
                "chunk_index": chunk.chunk_index,
                "content": chunk.content,
            }
            for chunk in chunks
        ]

    async def ask(self, q: str, top_k: int = 5) -> dict:
        context, sources = await self.chunk_service.build_context_from_search(q, top_k=top_k)
        if not context:
            return {
                "query": q,
                "answer": "I cannot answer this based on the provided documents.",
                "sources": [],
            }

        answer = await generate_answer(q, context)
        return {"query": q, "answer": answer, "sources": sources}
