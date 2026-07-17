"""Tests for /api/v1/projects/{project_id}/files and workspace/materialize routes."""

from unittest.mock import AsyncMock
from uuid import uuid4

from garagedeployer.api.dependencies import get_manage_workspace_use_case
from garagedeployer.api.main import app
from garagedeployer.domain.exceptions import (
    BinaryFileError,
    FileNotInWorkspaceError,
    FileTooLargeError,
    GenerationNotFoundError,
    PathTraversalError,
    ProjectNotFoundError,
    WorkspaceNotFoundError,
)
from garagedeployer.domain.models.workspace import FileEntry


def _override(use_case: AsyncMock) -> None:
    app.dependency_overrides[get_manage_workspace_use_case] = lambda: use_case


def test_list_files_returns_entries(client) -> None:
    use_case = AsyncMock()
    use_case.list_files.return_value = [
        FileEntry(path="main.py", size=12),
        FileEntry(path="src/app.py", size=34),
    ]
    _override(use_case)

    response = client.get(f"/api/v1/projects/{uuid4()}/files")

    assert response.status_code == 200
    assert response.json() == {
        "files": [
            {"path": "main.py", "size": 12},
            {"path": "src/app.py", "size": 34},
        ]
    }


def test_list_files_unknown_project_returns_404(client) -> None:
    use_case = AsyncMock()
    use_case.list_files.side_effect = ProjectNotFoundError("nope")
    _override(use_case)

    assert client.get(f"/api/v1/projects/{uuid4()}/files").status_code == 404


def test_read_file_returns_content(client) -> None:
    use_case = AsyncMock()
    use_case.read_file.return_value = "print('hi')\n"
    _override(use_case)
    project_id = uuid4()

    response = client.get(f"/api/v1/projects/{project_id}/files/src/main.py")

    assert response.status_code == 200
    assert response.json() == {"path": "src/main.py", "content": "print('hi')\n"}
    use_case.read_file.assert_awaited_once_with(project_id, "src/main.py")


def test_read_file_traversal_returns_400(client) -> None:
    use_case = AsyncMock()
    use_case.read_file.side_effect = PathTraversalError("escape attempt")
    _override(use_case)

    response = client.get(f"/api/v1/projects/{uuid4()}/files/..%2Fescape.txt")

    assert response.status_code == 400


def test_read_missing_file_returns_404(client) -> None:
    use_case = AsyncMock()
    use_case.read_file.side_effect = FileNotInWorkspaceError("nope")
    _override(use_case)

    assert client.get(f"/api/v1/projects/{uuid4()}/files/nope.py").status_code == 404


def test_read_missing_workspace_returns_404(client) -> None:
    use_case = AsyncMock()
    use_case.read_file.side_effect = WorkspaceNotFoundError("no workspace")
    _override(use_case)

    assert client.get(f"/api/v1/projects/{uuid4()}/files/main.py").status_code == 404


def test_read_binary_file_returns_415(client) -> None:
    use_case = AsyncMock()
    use_case.read_file.side_effect = BinaryFileError("not text")
    _override(use_case)

    assert client.get(f"/api/v1/projects/{uuid4()}/files/logo.png").status_code == 415


def test_read_oversized_file_returns_415(client) -> None:
    use_case = AsyncMock()
    use_case.read_file.side_effect = FileTooLargeError("too big")
    _override(use_case)

    assert client.get(f"/api/v1/projects/{uuid4()}/files/big.bin").status_code == 415


def test_write_file_returns_204(client) -> None:
    use_case = AsyncMock()
    _override(use_case)
    project_id = uuid4()

    response = client.put(
        f"/api/v1/projects/{project_id}/files/src/new.py", json={"content": "x = 1\n"}
    )

    assert response.status_code == 204
    use_case.write_file.assert_awaited_once_with(project_id, "src/new.py", "x = 1\n")


def test_write_file_missing_body_returns_422(client) -> None:
    use_case = AsyncMock()
    _override(use_case)

    response = client.put(f"/api/v1/projects/{uuid4()}/files/new.py", json={})

    assert response.status_code == 422
    use_case.write_file.assert_not_awaited()


def test_delete_file_returns_204(client) -> None:
    use_case = AsyncMock()
    _override(use_case)
    project_id = uuid4()

    response = client.delete(f"/api/v1/projects/{project_id}/files/old.py")

    assert response.status_code == 204
    use_case.delete_file.assert_awaited_once_with(project_id, "old.py")


def test_materialize_returns_201_with_file_list(client) -> None:
    use_case = AsyncMock()
    use_case.materialize_generation.return_value = [FileEntry(path="main.py", size=5)]
    _override(use_case)
    project_id, generation_id = uuid4(), uuid4()

    response = client.post(
        f"/api/v1/projects/{project_id}/workspace/materialize",
        json={"generation_id": str(generation_id)},
    )

    assert response.status_code == 201
    assert response.json() == {"files": [{"path": "main.py", "size": 5}]}
    use_case.materialize_generation.assert_awaited_once_with(project_id, generation_id)


def test_materialize_unknown_generation_returns_404(client) -> None:
    use_case = AsyncMock()
    use_case.materialize_generation.side_effect = GenerationNotFoundError("nope")
    _override(use_case)

    response = client.post(
        f"/api/v1/projects/{uuid4()}/workspace/materialize",
        json={"generation_id": str(uuid4())},
    )

    assert response.status_code == 404
