"""Smoke tests for domain port ABCs not otherwise implemented in this phase.

These ports (BuildPipeline, CodeGenerator, DatabaseProvisioner, ContainerOrchestrator,
SecretManager) define interfaces for adapters that land in later phases. There is no
behavior to test yet, but importing them keeps `garagedeployer.domain` coverage
meaningful and catches import-time errors (bad type hints, circular imports) early.
"""

from abc import ABC

from garagedeployer.domain.ports.build_pipeline import BuildPipeline
from garagedeployer.domain.ports.code_generator import CodeGenerator
from garagedeployer.domain.ports.db_provisioner import DatabaseProvisioner
from garagedeployer.domain.ports.orchestrator import ContainerOrchestrator
from garagedeployer.domain.ports.secret_manager import SecretManager


def test_build_pipeline_is_an_abstract_port() -> None:
    assert issubclass(BuildPipeline, ABC)
    assert BuildPipeline.__abstractmethods__ == frozenset({"build", "get_logs"})


def test_code_generator_is_an_abstract_port() -> None:
    assert issubclass(CodeGenerator, ABC)
    assert CodeGenerator.__abstractmethods__ == frozenset({"generate", "iterate"})


def test_database_provisioner_is_an_abstract_port() -> None:
    assert issubclass(DatabaseProvisioner, ABC)
    assert DatabaseProvisioner.__abstractmethods__ == frozenset(
        {"provision", "get_connection_string", "deprovision"}
    )


def test_container_orchestrator_is_an_abstract_port() -> None:
    assert issubclass(ContainerOrchestrator, ABC)
    assert ContainerOrchestrator.__abstractmethods__ == frozenset(
        {"deploy", "stop", "get_status", "create_network", "teardown_project"}
    )


def test_secret_manager_is_an_abstract_port() -> None:
    assert issubclass(SecretManager, ABC)
    assert SecretManager.__abstractmethods__ == frozenset(
        {"generate", "store", "retrieve", "rotate", "delete"}
    )
