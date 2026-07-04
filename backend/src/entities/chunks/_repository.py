from sqlalchemy import delete

from ..base import BaseRepository
from ._model import Chunk


class ChunksRepository(BaseRepository):
    def __init__(self):
        super().__init__(Chunk)

    async def create_all(self, objects: list[Chunk]) -> list[Chunk]:
        if not objects:
            return []
        async with self.get_session() as session:
            session.add_all(objects)
            await session.commit()
            for obj in objects:
                await session.refresh(obj)
            return objects

    async def delete_by_document(self, document_id: int):
        async with self.get_session() as session:
            stmt = delete(Chunk).where(Chunk.document_id == document_id)
            await session.execute(stmt)
            await session.commit()
