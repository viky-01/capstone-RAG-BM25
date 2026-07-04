import asyncio
import os

from langchain_huggingface import HuggingFaceEmbeddings
from loguru import logger

os.environ["TOKENIZERS_PARALLELISM"] = "false"

_langchain_embeddings = None


def get_langchain_embeddings() -> HuggingFaceEmbeddings:
    """Single shared embedding model for chunking and vector search."""
    global _langchain_embeddings
    if _langchain_embeddings is None:
        logger.info("Loading Hugging Face embedding model...")
        try:
            _langchain_embeddings = HuggingFaceEmbeddings(
                model_name="all-MiniLM-L6-v2",
                model_kwargs={"local_files_only": True},
            )
        except Exception:
            logger.info("Local model not found. Downloading model...")
            _langchain_embeddings = HuggingFaceEmbeddings(model_name="all-MiniLM-L6-v2")
    return _langchain_embeddings


async def get_embedding(text: str) -> list[float]:
    """Generates a dense vector embedding using the shared model."""
    if not text:
        return []

    embedder = get_langchain_embeddings()
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(None, embedder.embed_query, text)
