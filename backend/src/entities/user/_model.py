from sqlalchemy import Column, String
from src.entities.base._model import BaseModel_


class User(BaseModel_):
    __tablename__ = "users"

    external_id = Column(String(255), unique=True, nullable=False, index=True)
    full_name = Column(String(255), nullable=True)
    role = Column(String(50), nullable=False, server_default="user")
