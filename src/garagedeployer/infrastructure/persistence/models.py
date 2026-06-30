"""SQLAlchemy 2.0 declarative ORM models for the persistence adapter.

These are infrastructure-only representations of the domain aggregates. They must
never be imported from `garagedeployer.domain` — mapping between the two lives in
`adapter.py`.
"""

from datetime import datetime

from sqlalchemy import JSON, ForeignKey
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    """Declarative base for all persistence models."""


class ProjectModel(Base):
    """ORM representation of a Project aggregate root."""

    __tablename__ = "projects"

    id: Mapped[str] = mapped_column(primary_key=True)
    name: Mapped[str]
    status: Mapped[str]
    created_at: Mapped[datetime]

    services: Mapped[list["ServiceModel"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    builds: Mapped[list["BuildModel"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    generations: Mapped[list["GenerationModel"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    deployment: Mapped["DeploymentModel | None"] = relationship(
        back_populates="project", uselist=False, cascade="all, delete-orphan"
    )


class ServiceModel(Base):
    """ORM representation of a Service entity."""

    __tablename__ = "services"

    id: Mapped[str] = mapped_column(primary_key=True)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"))
    name: Mapped[str]
    type: Mapped[str]
    db_type: Mapped[str | None] = mapped_column(nullable=True)
    port_mapping: Mapped[dict[str, int]] = mapped_column(JSON, default=dict)
    env_vars: Mapped[dict[str, str]] = mapped_column(JSON, default=dict)
    volumes: Mapped[list[str]] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime]

    project: Mapped["ProjectModel"] = relationship(back_populates="services")


class DeploymentModel(Base):
    """ORM representation of a Deployment entity."""

    __tablename__ = "deployments"

    id: Mapped[str] = mapped_column(primary_key=True)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), unique=True)
    name: Mapped[str]
    status: Mapped[str]
    container_refs: Mapped[dict[str, str]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime]

    project: Mapped["ProjectModel"] = relationship(back_populates="deployment")


class BuildModel(Base):
    """ORM representation of a Build entity."""

    __tablename__ = "builds"

    id: Mapped[str] = mapped_column(primary_key=True)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"))
    name: Mapped[str]
    status: Mapped[str]
    logs: Mapped[list[str]] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime]

    project: Mapped["ProjectModel"] = relationship(back_populates="builds")


class GenerationModel(Base):
    """ORM representation of a Generation entity."""

    __tablename__ = "generations"

    id: Mapped[str] = mapped_column(primary_key=True)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"))
    name: Mapped[str]
    status: Mapped[str]
    prompt: Mapped[str]
    result_code: Mapped[dict[str, str]] = mapped_column(JSON, default=dict)
    feedback_history: Mapped[list[str]] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime]

    project: Mapped["ProjectModel"] = relationship(back_populates="generations")
