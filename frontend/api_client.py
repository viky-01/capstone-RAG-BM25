import os
from typing import Any, Dict, Optional

import httpx


class ApiError(Exception):
    def __init__(self, status_code: int, detail: str):
        self.status_code = status_code
        self.detail = detail
        super().__init__(f"{status_code}: {detail}")


class BackendClient:
    def __init__(self, base_url: str, token: str, timeout: float = 120.0):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.upload_timeout = float(os.getenv("API_UPLOAD_TIMEOUT", "300.0"))
        self._headers = {"Authorization": f"Bearer {token}"}

    def _handle(self, response: httpx.Response) -> Any:
        if response.status_code >= 400:
            detail = response.text
            try:
                detail = response.json().get("detail", detail)
            except Exception:
                pass
            raise ApiError(response.status_code, str(detail))
        if response.status_code == 204:
            return None
        if not response.content:
            return None
        return response.json()

    def health(self) -> dict:
        with httpx.Client(timeout=self.timeout) as client:
            response = client.get(f"{self.base_url}/api/health")
            return self._handle(response)

    def list_documents(self, page: int = 1, page_size: int = 20) -> dict:
        with httpx.Client(timeout=self.timeout) as client:
            response = client.get(
                f"{self.base_url}/api/v1/documents/",
                params={"page": page, "page_size": page_size},
                headers=self._headers,
            )
            return self._handle(response)

    def get_document(self, document_id: int) -> dict:
        with httpx.Client(timeout=self.timeout) as client:
            response = client.get(
                f"{self.base_url}/api/v1/documents/{document_id}",
                headers=self._headers,
            )
            return self._handle(response)

    def delete_document(self, document_id: int) -> None:
        with httpx.Client(timeout=self.timeout) as client:
            response = client.delete(
                f"{self.base_url}/api/v1/documents/{document_id}",
                headers=self._headers,
            )
            self._handle(response)

    def upload_document(self, filename: str, content: bytes, content_type: str) -> dict:
        with httpx.Client(timeout=self.upload_timeout) as client:
            response = client.post(
                f"{self.base_url}/api/v1/documents/upload",
                headers=self._headers,
                files={"file": (filename, content, content_type)},
            )
            return self._handle(response)

    def get_document_status(self, document_id: int) -> dict:
        with httpx.Client(timeout=self.timeout) as client:
            response = client.get(
                f"{self.base_url}/api/v1/documents/status/{document_id}",
                headers=self._headers,
            )
            return self._handle(response)

    def get_document_chunks(self, document_id: int) -> list:
        with httpx.Client(timeout=self.timeout) as client:
            response = client.get(
                f"{self.base_url}/api/v1/documents/chunks/{document_id}",
                headers=self._headers,
            )
            return self._handle(response)

    def search(
        self,
        mode: str,
        query: str,
        top_k: int = 5,
    ):
        routes = {
            "bm25": "BM25",
            "dense": "dense",
            "hybrid": "hybrid",
            "reranked": "reranked",
            "compare": "compare",
        }
        path = routes.get(mode, mode)
        with httpx.Client(timeout=self.timeout) as client:
            response = client.get(
                f"{self.base_url}/api/v1/documents/search/{path}",
                params={"q": query, "top_k": top_k},
                headers=self._headers,
            )
            return self._handle(response)

    def ask(self, query: str, top_k: int = 5) -> dict:
        with httpx.Client(timeout=self.timeout) as client:
            response = client.get(
                f"{self.base_url}/api/v1/documents/search/ask",
                params={"q": query, "top_k": top_k},
                headers=self._headers,
            )
            return self._handle(response)

    def list_audit_logs(self, page: int = 1, page_size: int = 20) -> dict:
        with httpx.Client(timeout=self.timeout) as client:
            response = client.get(
                f"{self.base_url}/api/v1/audit-logs/",
                params={"page": page, "page_size": page_size},
                headers=self._headers,
            )
            return self._handle(response)

    def list_chunks(self, page: int = 1, page_size: int = 20) -> dict:
        with httpx.Client(timeout=self.timeout) as client:
            response = client.get(
                f"{self.base_url}/api/v1/chunks/",
                params={"page": page, "page_size": page_size},
                headers=self._headers,
            )
            return self._handle(response)
