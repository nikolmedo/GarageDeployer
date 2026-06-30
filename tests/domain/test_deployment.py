from uuid import uuid4

import pytest
from pydantic import ValidationError

from garagedeployer.domain.models.deployment import Deployment


def test_deployment_is_frozen() -> None:
    deployment = Deployment(project_id=uuid4(), name="deploy-1")

    with pytest.raises(ValidationError):
        deployment.name = "renamed"  # type: ignore[misc]


def test_container_refs_stored_correctly() -> None:
    refs = {"web": "container-123", "db": "container-456"}

    deployment = Deployment(project_id=uuid4(), name="deploy-1", container_refs=refs)

    assert deployment.container_refs == refs
