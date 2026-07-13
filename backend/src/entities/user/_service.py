from ..base import BaseService
from ._repository import UserRepository


class UserService(BaseService):
    def __init__(self):
        super().__init__(UserRepository)

    async def get_or_create_user(
        self, external_id: str, full_name: str | None = None, role: str = "user"
    ):
        users = await self.repository.list(
            page_size=1,
            filter_by={"external_id": external_id},
        )
        if users:
            return users[0]

        from ._model import User
        new_user = User(
            external_id=external_id,
            full_name=full_name,
            role=role,
        )
        return await self.repository.create(new_user)
