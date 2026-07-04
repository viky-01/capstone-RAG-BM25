from datetime import datetime
from typing import Literal, Optional

from ..base import BaseSchema


class DocumentSchema(BaseSchema):
    title: Optional[str] = None
    content: Optional[str] = None
    url: Optional[str] = None
    status: Optional[Literal["processing", "ready", "failed"]] = None
    failure_reason: Optional[str] = None
    processing_started_at: Optional[datetime] = None
    processing_completed_at: Optional[datetime] = None
