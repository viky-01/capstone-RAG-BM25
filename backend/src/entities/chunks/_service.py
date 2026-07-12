import asyncio
from datetime import datetime

from langchain_experimental.text_splitter import SemanticChunker
from loguru import logger

from src.utils._embeddings import get_embedding, get_langchain_embeddings
from src.utils._pinecone_client import (
    delete_vectors_by_filter,
    query_vectors,
    upsert_vectors,
)
from src.utils._reranker import rerank_results
from src.utils._safe_sync import safe_to_thread
from src.utils.bm25 import BM25
from ..base import BaseService
from ..document._repository import DocumentRepository
from ._model import Chunk
from ._repository import ChunksRepository


class ChunkService(BaseService):
    _bm25_cache: dict = {}

    def __init__(self):
        super().__init__(ChunksRepository)
        self.document_repository = DocumentRepository()

    def invalidate_bm25_cache(self):
        self._bm25_cache.clear()

    async def _get_bm25(self):
        if None in self._bm25_cache:
            return self._bm25_cache[None]

        chunks = await self.repository.list(page_size=10000)

        if not chunks:
            return None, []

        logger.info("Refitting BM25 index over chunks...")
        corpus = [c.content for c in chunks]
        bm25 = BM25()
        bm25.fit(corpus)

        self._bm25_cache[None] = (bm25, chunks)
        return bm25, chunks

    async def bm25_search(self, q: str, top_k: int = 20) -> list[dict]:
        bm25, chunks = await self._get_bm25()

        if not bm25:
            return []

        results = []
        for chunk in chunks:
            score = bm25.score(q, chunk.content)
            if score > 0:
                results.append(
                    {
                        "chunk_id": str(chunk.id),
                        "document_id": str(chunk.document_id),
                        "score": score,
                    }
                )

        results.sort(key=lambda x: x["score"], reverse=True)
        return results[:top_k]

    async def dense_search(self, q: str, top_k: int = 20) -> list[dict]:
        query_vector = await get_embedding(q)
        matches = await query_vectors(query_vector, top_k=top_k)

        results = []
        seen_chunk_ids = set()
        for match in matches:
            chunk_id = str(match["id"])
            if chunk_id not in seen_chunk_ids:
                results.append(
                    {
                        "chunk_id": chunk_id,
                        "document_id": str(match.get("metadata", {}).get("document_id", "")),
                        "score": match["score"],
                    }
                )
                seen_chunk_ids.add(chunk_id)

        return results

    def _rrf_fuse(self, result_sets: list[list[dict]], top_k: int) -> list[dict]:
        rrf_k = 60
        rrf_scores: dict[str, dict] = {}

        for results in result_sets:
            for rank, item in enumerate(results, start=1):
                chunk_id = item["chunk_id"]
                if chunk_id not in rrf_scores:
                    rrf_scores[chunk_id] = {
                        "chunk_id": chunk_id,
                        "document_id": item.get("document_id", ""),
                        "score": 0.0,
                    }
                rrf_scores[chunk_id]["score"] += 1.0 / (rrf_k + rank)

        return sorted(rrf_scores.values(), key=lambda x: x["score"], reverse=True)[:top_k]

    async def hybrid_search(self, q: str, top_k: int = 5) -> list[dict]:
        bm25_results, dense_results = await asyncio.gather(
            self.bm25_search(q, top_k=20),
            self.dense_search(q, top_k=20),
        )
        return self._rrf_fuse([bm25_results, dense_results], top_k=top_k)

    async def _fetch_chunks_by_ids(self, chunk_ids: list[int]) -> dict[str, Chunk]:
        if not chunk_ids:
            return {}
        db_chunks = await self.repository.list(
            page_size=len(chunk_ids),
            filter_by={"id__in": ",".join(map(str, chunk_ids))},
        )
        return {str(c.id): c for c in db_chunks}

    async def _rerank_with_chunk_text(self, q: str, top_k: int = 5) -> list[dict]:
        rrf_results = await self.hybrid_search(q, top_k=20)
        if not rrf_results:
            return []

        chunk_map = await self._fetch_chunks_by_ids([int(r["chunk_id"]) for r in rrf_results])

        for r in rrf_results:
            chunk = chunk_map.get(r["chunk_id"])
            r["text"] = chunk.content if chunk else ""
            if chunk:
                r["chunk_index"] = chunk.chunk_index

        valid_results = [r for r in rrf_results if r["text"]]
        if not valid_results:
            return []

        return await rerank_results(q, valid_results, top_n=top_k)

    async def reranked_search(self, q: str, top_k: int = 5) -> list[dict]:
        results = await self._rerank_with_chunk_text(q, top_k=top_k)
        for r in results:
            r.pop("text", None)
            r.pop("chunk_index", None)
        return results

    async def list_by_document(self, document_id: int) -> list:
        return await self.repository.list(
            page_size=10000,
            filter_by={"document_id": document_id},
            order_by=["chunk_index"],
        )

    async def build_context_from_search(self, q: str, top_k: int = 5) -> tuple[str, list[dict]]:
        results = await self._rerank_with_chunk_text(q, top_k=top_k)
        if not results:
            return "", []

        context_parts = []
        sources = []
        for r in results:
            text = r.get("text")
            if not text:
                continue
            context_parts.append(text)
            sources.append(
                {
                    "chunk_id": r["chunk_id"],
                    "document_id": r.get("document_id"),
                    "score": r.get("rerank_score", r.get("score")),
                    "chunk_index": r.get("chunk_index"),
                }
            )

        return "\n\n---\n\n".join(context_parts), sources

    def _split_semantically(self, content: str) -> list[str]:
        embedder = get_langchain_embeddings()
        chunker = SemanticChunker(embedder, breakpoint_threshold_type="percentile")
        docs = chunker.create_documents([content])
        return [doc.page_content for doc in docs if doc.page_content.strip()]

    async def process_chunks(self, document_id: int, title: str, content: str):
        try:
            logger.info(f"Semantically chunking document {document_id}...")
            chunks = await safe_to_thread(self._split_semantically, content)
            if not chunks:
                await self.document_repository.patch(document_id, status="ready")
                return

            chunk_models = [
                Chunk(document_id=document_id, chunk_index=i, content=chunk_text)
                for i, chunk_text in enumerate(chunks)
            ]
            created_chunks = await self.repository.create_all(chunk_models)
            self.invalidate_bm25_cache()

            embedding_tasks = [get_embedding(chunk.content) for chunk in created_chunks]
            embeddings = await asyncio.gather(*embedding_tasks)

            vectors_to_upsert = []
            for chunk, vector in zip(created_chunks, embeddings):
                if not vector:
                    continue
                vectors_to_upsert.append(
                    {
                        "id": str(chunk.id),
                        "values": vector,
                        "metadata": {
                            "title": title,
                            "chunk_index": chunk.chunk_index,
                            "document_id": document_id,
                        },
                    }
                )

            await upsert_vectors(vectors_to_upsert)

            await self.document_repository.patch(
                document_id,
                status="ready",
                processing_completed_at=datetime.utcnow(),
            )
            logger.info(
                f"Chunking complete — {len(chunks)} chunks created and indexed for '{title}'"
            )

        except Exception as e:
            await self.document_repository.patch(
                document_id,
                status="failed",
                failure_reason=str(e),
                processing_completed_at=datetime.utcnow(),
            )
            logger.error(f"Chunking failed for document {document_id}: {e}")
            await self.cleanup_orphaned_document_resources(document_id)
            raise

    async def cleanup_orphaned_document_resources(self, document_id: int):
        """Removes chunks from both DB and Pinecone on failure or document deletion."""
        try:
            await delete_vectors_by_filter(filter={"document_id": {"$eq": document_id}})
        except Exception as e:
            logger.error(f"Failed to clean up Pinecone vectors for doc {document_id}: {e}")
        try:
            await self.repository.delete_by_document(document_id)
            self.invalidate_bm25_cache()
        except Exception as e:
            logger.error(f"Failed to clean up DB chunks for doc {document_id}: {e}")

    async def _add_document_names(self, results: list[dict]) -> list[dict]:
        if not results:
            return results
        doc_ids = list({int(r["document_id"]) for r in results if r.get("document_id")})
        if not doc_ids:
            return results
        documents = await self.document_repository.list(
            page_size=len(doc_ids),
            filter_by={"id__in": ",".join(map(str, doc_ids))},
        )
        doc_map = {str(doc.id): doc.title for doc in documents}
        for r in results:
            doc_id = str(r.get("document_id", ""))
            r["document_name"] = doc_map.get(doc_id, "Unknown")
        return results
