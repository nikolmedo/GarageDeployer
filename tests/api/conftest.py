"""Shared fixtures for API route tests.

First shared conftest in the repo -- justified because route tests all need
consistent `app.dependency_overrides` handling across many files, unlike the
self-contained infrastructure adapter tests elsewhere in the suite.
"""

import pytest
from fastapi.testclient import TestClient

from garagedeployer.api.main import app


@pytest.fixture
def client():
    yield TestClient(app)
    app.dependency_overrides.clear()
