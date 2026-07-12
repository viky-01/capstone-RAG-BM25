from fastapi import (
    BackgroundTasks,
    Body,
    File,
    HTTPException,
    Query,
    Request,
    UploadFile,
)

from src.utils.file_parser import extract_text_from_file

from ..base import BaseController
from ._schema import DocumentSchema
from ._service import DocumentService


class DocumentController(BaseController):
    def __init__(self):
        super().__init__(DocumentService)
        self.service: DocumentService = self.service

        self.router.add_api_route("/search/BM25", self.bm25_search, methods=["GET"])
        self.router.add_api_route("/search/dense", self.dense_search, methods=["GET"])
        self.router.add_api_route("/search/hybrid", self.hybrid_search, methods=["GET"])
        self.router.add_api_route("/search/reranked", self.reranked_search, methods=["GET"])
        self.router.add_api_route("/search/compare", self.compare_search, methods=["GET"])
        self.router.add_api_route("/search/ask", self.ask, methods=["GET"])
        self.router.add_api_route("/upload", self.upload_file, methods=["POST"])
        self.router.add_api_route("/status/{document_id}", self.get_status, methods=["GET"])
        self.router.add_api_route("/chunks/{document_id}", self.get_chunks, methods=["GET"])

    async def upload_file(
        self,
        background_tasks: BackgroundTasks,
        file: UploadFile = File(...),
    ):
        if not file.filename:
            raise HTTPException(status_code=400, detail="No file selected.")

        try:
            content = await extract_text_from_file(file)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))

        return await self.service.ingest(
            title=file.filename,
            content=content,
            background_tasks=background_tasks,
        )

    async def bm25_search(self, q: str, top_k: int = Query(20)):
        if not q:
            raise HTTPException(status_code=400, detail="Query parameter 'q' is required.")
        return await self.service.bm25_search(q, top_k=top_k)

    async def dense_search(self, q: str, top_k: int = Query(20)):
        if not q:
            raise HTTPException(status_code=400, detail="Query parameter 'q' is required.")
        return await self.service.dense_search(q, top_k=top_k)

    async def hybrid_search(self, q: str, top_k: int = Query(5)):
        if not q:
            raise HTTPException(status_code=400, detail="Query parameter 'q' is required.")
        return await self.service.hybrid_search(q, top_k=top_k)

    async def reranked_search(self, q: str, top_k: int = Query(5)):
        if not q:
            raise HTTPException(status_code=400, detail="Query parameter 'q' is required.")
        return await self.service.reranked_search(q, top_k=top_k)

    async def compare_search(self, q: str, top_k: int = Query(5)):
        if not q:
            raise HTTPException(status_code=400, detail="Query parameter 'q' is required.")
        return await self.service.compare_search(q, top_k=top_k)

    async def ask(self, q: str, top_k: int = Query(5)):
        if not q:
            raise HTTPException(status_code=400, detail="Query parameter 'q' is required.")
        try:
            return await self.service.ask(q, top_k=top_k)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))

    async def get_status(self, document_id: int):
        return await self.service.get_status(document_id)

    async def get_chunks(self, document_id: int):
        doc = await self.service.repository.get(document_id)
        if not doc:
            raise HTTPException(status_code=404, detail="Document not found")
        return await self.service.get_chunks(document_id)

    async def create(self, request: Request, data: DocumentSchema = Body(...)):
        return await super().create(request=request, data=data.model_dump())

    async def patch(self, id: int, request: Request, data: DocumentSchema = Body(...)):
        return await super().patch(
            id=id, request=request, data=data.model_dump(exclude_unset=True)
        )
