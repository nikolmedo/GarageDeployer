"""Routes for triggering and iterating on LLM-driven code generation."""

from uuid import UUID

from fastapi import APIRouter, Depends, status

from garagedeployer.api.dependencies import (
    get_generate_code_use_case,
    get_monitor_project_use_case,
)
from garagedeployer.api.schemas import GenerateRequest, GenerationResponse, IterateRequest
from garagedeployer.application.use_cases.generate_code import GenerateCode
from garagedeployer.application.use_cases.monitor_project import MonitorProject

router = APIRouter(tags=["generation"])


@router.post(
    "/projects/{project_id}/generations",
    response_model=GenerationResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_generation(
    project_id: UUID,
    body: GenerateRequest,
    use_case: GenerateCode = Depends(get_generate_code_use_case),
) -> GenerationResponse:
    """Generate new code for a project from a natural-language prompt."""
    generation = await use_case.execute(
        project_id,
        body.prompt,
        context={"app_type": body.app_type, "services": body.services},
    )
    return GenerationResponse.from_domain(generation)


@router.get("/projects/{project_id}/generations", response_model=list[GenerationResponse])
async def list_generations(
    project_id: UUID,
    use_case: MonitorProject = Depends(get_monitor_project_use_case),
) -> list[GenerationResponse]:
    """List every generation belonging to a project."""
    generations = await use_case.list_generations(project_id)
    return [GenerationResponse.from_domain(g) for g in generations]


@router.get(
    "/projects/{project_id}/generations/{generation_id}",
    response_model=GenerationResponse,
)
async def get_generation(
    project_id: UUID,
    generation_id: UUID,
    use_case: MonitorProject = Depends(get_monitor_project_use_case),
) -> GenerationResponse:
    """Retrieve a specific generation belonging to a project."""
    generation = await use_case.get_generation(project_id, generation_id)
    return GenerationResponse.from_domain(generation)


@router.post(
    "/projects/{project_id}/generations/{generation_id}/iterate",
    response_model=GenerationResponse,
)
async def iterate_generation(
    project_id: UUID,
    generation_id: UUID,
    body: IterateRequest,
    use_case: GenerateCode = Depends(get_generate_code_use_case),
) -> GenerationResponse:
    """Refine an existing generation based on user feedback."""
    generation = await use_case.iterate(project_id, generation_id, body.feedback)
    return GenerationResponse.from_domain(generation)
