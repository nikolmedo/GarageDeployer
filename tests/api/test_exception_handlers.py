"""Tests confirming the domain-exception -> HTTP-status-code mapping in
`api/exception_handlers.py`, including the MRO-precedence behavior that lets a
specific subclass registered at 404/400 win over a base class registered at 503.
"""

from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from garagedeployer.api.dependencies import get_get_project_use_case
from garagedeployer.api.main import app
from garagedeployer.domain.exceptions import (
    BuildNotFoundError,
    BuildPipelineError,
    CodeGenerationError,
    ContainerOrchestrationError,
    DeploymentOrchestrationError,
    DomainError,
    DuplicateDatabaseTypeError,
    GenerationNotFoundError,
    GenerationTimeoutError,
    ProjectNotDeployableError,
    ProjectNotFoundError,
)


class _UnmappedDomainError(DomainError):
    """A DomainError subclass with no explicit 404/400/503 registration.

    Used to confirm the base `DomainError` handler (500) is the true catch-all
    for exceptions that aren't otherwise categorized.
    """


@pytest.mark.parametrize(
    ("exc", "expected_status"),
    [
        # --- 404 group: exact registration wins even when a base class is
        # separately registered at 503 (MRO-precedence check).
        (ProjectNotFoundError("missing"), 404),
        (GenerationNotFoundError("missing"), 404),  # subclass of CodeGenerationError (503)
        (BuildNotFoundError("missing"), 404),  # subclass of BuildPipelineError (503)
        # --- 400 group
        (ProjectNotDeployableError("not deployable"), 400),
        (DuplicateDatabaseTypeError("duplicate"), 400),
        # --- 503 group (base classes, no more specific registration exists)
        (ContainerOrchestrationError("orchestration failure"), 503),
        (DeploymentOrchestrationError("deploy failure"), 503),
        (CodeGenerationError("codegen failure"), 503),
        (BuildPipelineError("build failure"), 503),
        # --- 504: GenerationTimeoutError overrides CodeGenerationError's 503
        (GenerationTimeoutError("gen timed out"), 504),
        # --- 500 catch-all: a genuinely unmapped DomainError subclass
        (_UnmappedDomainError("totally unforeseen failure"), 500),
    ],
)
def test_exception_maps_to_expected_status_code(client, exc, expected_status) -> None:
    project_id = uuid4()
    use_case = AsyncMock()
    use_case.execute.side_effect = exc
    app.dependency_overrides[get_get_project_use_case] = lambda: use_case

    response = client.get(f"/api/v1/projects/{project_id}")

    assert response.status_code == expected_status
    assert response.json() == {"detail": str(exc)}
