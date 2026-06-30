from uuid import uuid4

from garagedeployer.domain.models.build import Build


def test_append_log_adds_a_line() -> None:
    build = Build(project_id=uuid4(), name="build-1")

    build.append_log("step 1 done")

    assert build.logs == ["step 1 done"]


def test_get_logs_returns_a_copy() -> None:
    build = Build(project_id=uuid4(), name="build-1")
    build.append_log("step 1 done")

    logs = build.get_logs()
    logs.append("mutated externally")

    assert build.logs == ["step 1 done"]
