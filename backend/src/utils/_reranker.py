import os

import httpx
from loguru import logger


async def rerank_results(query: str, documents: list[dict], top_n: int = 5) -> list[dict]:
    """
    Reranks a list of documents using the Cohere Cross-Encoder API via raw HTTP.
    """
    if not documents:
        return []

    api_key = os.getenv("COHERE_API_KEY")
    if not api_key:
        logger.warning("COHERE_API_KEY is missing in .env. Skipping reranker.")
        return documents[:top_n]

    endpoint = "https://api.cohere.com/v1/rerank"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    docs_text = [doc.get("text", "") for doc in documents]

    payload = {
        "model": "rerank-english-v3.0",
        "query": query,
        "documents": docs_text,
        "top_n": top_n,
        "return_documents": False,
    }

    try:
        async with httpx.AsyncClient() as client:
            response = await client.post(endpoint, headers=headers, json=payload, timeout=15.0)
            response.raise_for_status()
            data = response.json()

            reranked = []
            for result in data["results"]:
                original_doc = documents[result["index"]].copy()
                original_doc["rerank_score"] = result["relevance_score"]
                reranked.append(original_doc)

            return reranked
    except httpx.HTTPError as e:
        logger.error(f"Failed to rerank with Cohere API: {e}")
        return documents[:top_n]
