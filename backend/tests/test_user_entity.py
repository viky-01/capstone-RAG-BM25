import uuid

from src.entities.user._model import User
from tests.base_entity_api_test import BaseEntityApiTest


class TestUserEntity(BaseEntityApiTest):
    __test__ = True
    endpoint = "/api/v1/users/"
    create_payload = {
        "external_id": "external_id_1",
        "full_name": "full_name_1",
        "role": "role_1",
    }
    update_payload = {"external_id": "updated_external_id_1"}
    invalid_payload = {}
    filter_field = "full_name"
    filter_value = "filter_full_name_1"
    other_filter_value = "filter_full_name_2"

    def build_create_payload(self):
        payload = dict(self.create_payload)
        payload["external_id"] = f"external_id_{uuid.uuid4().hex[:8]}"
        return payload

    def make_model(self, index: int, **overrides):
        _uid = uuid.uuid4().hex[:8]
        data = {
            "external_id": f"external_id_{index}_{_uid}",
            "full_name": f"full_name_{index}",
            "role": f"role_{index}",
        }
        data.update(overrides)
        return User(**data)
