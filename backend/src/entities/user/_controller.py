from fastapi import Body, Request

from ..base import BaseController
from ._schema import UserSchema
from ._service import UserService


class UserController(BaseController):
    def __init__(self):
        super().__init__(UserService)

    async def create(self, request: Request, data: UserSchema = Body(...)):
        return await super().create(request=request, data=data.model_dump())

    async def patch(self, id: int, request: Request, data: UserSchema = Body(...)):
        return await super().patch(id=id, request=request, data=data.model_dump(exclude_unset=True))
