"""Unit tests for TerraformAdapter.

`cdktf` is imported ONLY in this file (isolated from the rest of
`tests/infrastructure/`), and only by the one test that needs a real synthesis --
guarded by `pytest.importorskip` so a missing Node/jsii runtime degrades to a skip
instead of failing the whole suite. The `apply`/`plan`/`destroy` tests patch
`TerraformAdapter._run_cli` directly and never import cdktf at all.
"""

import json
from pathlib import Path
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest

from garagedeployer.domain.exceptions import (
    TerraformApplyError,
    TerraformDestroyError,
)
from garagedeployer.domain.models.project import Project
from garagedeployer.domain.models.service import Service, ServiceType
from garagedeployer.infrastructure.terraform.adapter import TerraformAdapter


def test_generate_terraform_config_writes_cdk_tf_json(tmp_path: Path) -> None:
    pytest.importorskip("cdktf")
    pytest.importorskip("cdktf_cdktf_provider_docker")

    adapter = TerraformAdapter(output_dir=tmp_path)
    project = Project(name="demo")
    project.add_service(Service(name="web", type=ServiceType.WEB_APP, port_mapping={8000: 80}))

    stack_dir = adapter.generate_terraform_config(project)

    cdk_tf_json = stack_dir / "cdk.tf.json"
    assert cdk_tf_json.exists()
    data = json.loads(cdk_tf_json.read_text())
    assert "docker_network" in data["resource"]
    assert "docker_container" in data["resource"]
    assert "docker_image" in data["resource"]
    assert "container-web" in data["resource"]["docker_container"]


async def test_apply_invokes_cli_with_expected_args(tmp_path: Path) -> None:
    adapter = TerraformAdapter(output_dir=tmp_path)
    project_id = uuid4()
    expected_dir = tmp_path / str(project_id) / "stacks" / f"project-{project_id}"

    with patch.object(
        TerraformAdapter, "_run_cli", new=AsyncMock(return_value="applied")
    ) as run_cli:
        result = await adapter.apply(project_id)

    run_cli.assert_awaited_once_with("apply", "--auto-approve", cwd=expected_dir)
    assert result == "applied"


async def test_apply_raises_terraform_apply_error_on_cli_failure(tmp_path: Path) -> None:
    adapter = TerraformAdapter(output_dir=tmp_path)

    with patch.object(
        TerraformAdapter, "_run_cli", new=AsyncMock(side_effect=RuntimeError("boom"))
    ):
        with pytest.raises(TerraformApplyError):
            await adapter.apply(uuid4())


async def test_plan_invokes_cli_with_plan_subcommand(tmp_path: Path) -> None:
    adapter = TerraformAdapter(output_dir=tmp_path)
    project_id = uuid4()
    expected_dir = tmp_path / str(project_id) / "stacks" / f"project-{project_id}"

    with patch.object(
        TerraformAdapter, "_run_cli", new=AsyncMock(return_value="planned")
    ) as run_cli:
        result = await adapter.plan(project_id)

    run_cli.assert_awaited_once_with("plan", cwd=expected_dir)
    assert result == "planned"


async def test_destroy_invokes_cli_with_destroy_subcommand_and_autoapprove(
    tmp_path: Path,
) -> None:
    adapter = TerraformAdapter(output_dir=tmp_path)
    project_id = uuid4()
    expected_dir = tmp_path / str(project_id) / "stacks" / f"project-{project_id}"

    with patch.object(
        TerraformAdapter, "_run_cli", new=AsyncMock(return_value="destroyed")
    ) as run_cli:
        result = await adapter.destroy(project_id)

    run_cli.assert_awaited_once_with("destroy", "--auto-approve", cwd=expected_dir)
    assert result == "destroyed"


async def test_destroy_raises_terraform_destroy_error_on_cli_failure(tmp_path: Path) -> None:
    adapter = TerraformAdapter(output_dir=tmp_path)

    with patch.object(
        TerraformAdapter, "_run_cli", new=AsyncMock(side_effect=RuntimeError("boom"))
    ):
        with pytest.raises(TerraformDestroyError):
            await adapter.destroy(uuid4())
