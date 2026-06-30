from uuid import uuid4

from garagedeployer.domain.models.generation import Generation


def test_record_feedback_appends_to_history() -> None:
    generation = Generation(project_id=uuid4(), name="gen-1", prompt="build me a todo app")

    generation.record_feedback("make the button blue")

    assert generation.feedback_history == ["make the button blue"]
