"""GarageDeployer: self-hosted vibe-coding platform."""

# Single source of truth for the running version. Must be kept in sync with
# pyproject.toml `[project] version` -- the release workflow tags releases from
# pyproject.toml, and the update checker compares GitHub release tags against
# this value. A test in tests/test_smoke.py enforces the sync.
__version__ = "0.1.0"
