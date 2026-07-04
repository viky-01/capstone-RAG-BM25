import os

from pinecone import Pinecone

from src.utils._safe_sync import safe_to_thread


def get_pinecone_index():
    api_key = os.getenv("PINECONE_API_KEY")
    index_name = os.getenv("PINECONE_INDEX_NAME")

    if not api_key or not index_name:
        raise ValueError("PINECONE_API_KEY and PINECONE_INDEX_NAME must be set in .env")

    pc = Pinecone(api_key=api_key)
    return pc.Index(index_name)


async def upsert_vector(doc_id: str, vector: list[float], metadata: dict):
    """Inserts or updates a single vector in Pinecone."""
    index = get_pinecone_index()
    await safe_to_thread(
        index.upsert,
        vectors=[{"id": str(doc_id), "values": vector, "metadata": metadata}],
    )


async def upsert_vectors(vectors: list[dict]):
    """Upserts a batch of vectors to Pinecone in a single operation."""
    if not vectors:
        return
    index = get_pinecone_index()
    await safe_to_thread(index.upsert, vectors=vectors)


async def query_vectors(query_vector: list[float], top_k: int = 5, filter: dict | None = None):
    """Searches Pinecone for the most similar vectors with metadata filtering."""
    index = get_pinecone_index()
    response = await safe_to_thread(
        index.query,
        vector=query_vector,
        top_k=top_k,
        include_metadata=True,
        filter=filter,
    )
    return response.get("matches", [])


async def delete_vectors_by_filter(filter: dict):
    """Deletes vectors from Pinecone based on metadata filters."""
    index = get_pinecone_index()
    await safe_to_thread(index.delete, filter=filter)
