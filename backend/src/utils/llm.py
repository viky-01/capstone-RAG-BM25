import os

import httpx
from loguru import logger


async def generate_answer(query: str, context: str) -> str:
    """Generates an answer using GitHub Models Chat API based on the provided context."""
    token = os.getenv("GITHUB_TOKEN")
    endpoint = os.getenv(
        "GITHUB_MODELS_CHAT_ENDPOINT",
        "https://models.inference.ai.azure.com/chat/completions",
    )
    model_name = os.getenv("GITHUB_CHAT_MODEL", "gpt-4o")

    if not token:
        raise ValueError("GITHUB_TOKEN must be set in .env")

    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }

    system_prompt = (
        "You are a helpful assistant. Answer the user's question using ONLY the provided context. "
        "If the answer is not contained in the context, say 'I cannot answer this based on the provided documents.'"
    )

    payload = {
        "model": model_name,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": f"Context:\n{context}\n\nQuestion:\n{query}"},
        ],
        "temperature": 0.2,
    }

    try:
        async with httpx.AsyncClient() as client:
            response = await client.post(endpoint, headers=headers, json=payload, timeout=30.0)
            response.raise_for_status()
            data = response.json()
            return data["choices"][0]["message"]["content"]
    except httpx.HTTPError as e:
        logger.error(f"Failed to fetch completion from GitHub API: {e}")
        raise ValueError(f"Could not generate answer: {str(e)}")
