from ..base import BaseRepository
from ._model import Document


class DocumentRepository(BaseRepository):
    def __init__(self):
        super().__init__(Document)
