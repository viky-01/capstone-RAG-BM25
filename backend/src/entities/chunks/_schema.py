from typing import Optional

from ..base import BaseSchema


class ChunkSchema(BaseSchema):
    document_id: Optional[int] = None
    chunk_index: Optional[int] = None
    content: Optional[str] = None
