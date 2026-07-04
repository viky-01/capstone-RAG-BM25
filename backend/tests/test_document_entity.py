from datetime import date, datetime

from src.entities.document._model import Document
from tests.base_entity_api_test import BaseEntityApiTest


class TestDocumentEntity(BaseEntityApiTest):
    __test__ = True
    endpoint = "/api/v1/documents/"
    create_payload = {
        "title": "title_1",
        "content": "content_1",
        "url": "url_1",
        "status": "status_1",
        "failure_reason": "failure_reason_1",
        "processing_started_at": "2026-01-01T00:00:00",
        "processing_completed_at": "2026-01-01T00:00:00",
    }
    update_payload = {"title": "updated_title_1"}
    invalid_payload = {}
    filter_field = "title"
    filter_value = "filter_title_1"
    other_filter_value = "filter_title_2"

    def make_model(self, index: int, **overrides):
        data = {
            "title": f"title_{index}",
            "content": f"content_{index}",
            "url": f"url_{index}",
            "status": f"status_{index}",
            "failure_reason": f"failure_reason_{index}",
            "processing_started_at": datetime(2026, 1, index),
            "processing_completed_at": datetime(2026, 1, index),
        }
        data.update(overrides)
        return Document(**data)
