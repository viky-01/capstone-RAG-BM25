from sqlalchemy import Column, ForeignKey, Integer, Text

from src.entities.base._model import BaseModel_


class Chunk(BaseModel_):
    __tablename__ = "chunks"

    document_id = Column(
        Integer,
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    chunk_index = Column(Integer, nullable=False)
    content = Column(Text, nullable=False)
