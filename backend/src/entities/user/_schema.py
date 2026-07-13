from typing import Any, Dict, Optional

from ..base import BaseSchema


class UserSchema(BaseSchema):
    external_id: Optional[str] = None
    full_name: Optional[str] = None
    role: Optional[str] = None
