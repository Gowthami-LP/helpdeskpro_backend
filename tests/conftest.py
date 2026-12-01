from collections.abc import Iterator
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    mongo_client = MagicMock()
    database = MagicMock()
    create_indexes = MagicMock()

    monkeypatch.setattr("app.main.create_mongo_client", lambda: mongo_client)
    monkeypatch.setattr("app.main.get_database", lambda _: database)
    monkeypatch.setattr("app.main.create_indexes", create_indexes)

    with TestClient(app) as test_client:
        yield test_client

    create_indexes.assert_called_once_with(database)
    mongo_client.close.assert_called_once_with()
