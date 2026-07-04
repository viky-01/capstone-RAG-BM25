from fastapi import Body, Request

from ..base import BaseController
from ._schema import ChunkSchema
from ._service import ChunkService


class ChunksController(BaseController):
    def __init__(self):
        super().__init__(ChunkService)

    async def create(self, request: Request, data: ChunkSchema = Body(...)):
        return await super().create(request=request, data=data.model_dump())

    async def patch(self, id: int, request: Request, data: ChunkSchema = Body(...)):
        return await super().patch(
            id=id, request=request, data=data.model_dump(exclude_unset=True)
        )
