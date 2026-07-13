from ..base import BaseRepository
from ._model import User


class UserRepository(BaseRepository):
    def __init__(self):
        super().__init__(User)
