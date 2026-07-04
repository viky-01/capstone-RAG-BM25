from sqlalchemy import Column, String, Text, DateTime
from src.entities.base._model import BaseModel_


class Document(BaseModel_):
    __tablename__ = "documents"

    title = Column(String(255), nullable=False)
    content = Column(Text, nullable=False)
    url = Column(String(1024), nullable=True)
    status = Column(String(50), nullable=False, server_default="processing")
    failure_reason = Column(Text, nullable=True)
    processing_started_at = Column(DateTime, nullable=True)
    processing_completed_at = Column(DateTime, nullable=True)