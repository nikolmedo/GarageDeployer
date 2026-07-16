"""GitHub-releases update checker.

Infrastructure adapter with no domain port: "is a newer release published on
GitHub?" is operator observability, not a domain concept (same documented
exception as the Docker observability endpoints in api/routes/system.py).

Talks only to the fixed, unauthenticated GitHub REST endpoint
`GET /repos/{owner}/{repo}/releases/latest`.
"""

import re
from dataclasses import dataclass

import httpx

GITHUB_API_BASE_URL = "https://api.github.com"


class UpdateCheckError(Exception):
    """Raised when the GitHub releases API cannot be reached or returns an error."""


@dataclass(frozen=True)
class UpdateCheckResult:
    """Outcome of one update check.

    latest_version/release_url/release_notes are None when the repository has
    no published releases yet (GitHub returns 404 for releases/latest).
    """

    current_version: str
    latest_version: str | None
    update_available: bool
    release_url: str | None
    release_notes: str | None


def parse_version(version: str) -> tuple[int, ...]:
    """Parse "v1.2.3" / "1.2.3" / "1.2.3-rc1" into a comparable int tuple.

    Lenient by design: release tags are human-authored, so each dot segment
    contributes its leading digits (missing digits -> 0) rather than raising.
    """
    segments = version.strip().lstrip("vV").split(".")
    parsed = []
    for segment in segments:
        match = re.match(r"\d+", segment)
        parsed.append(int(match.group()) if match else 0)
    return tuple(parsed)


def _is_newer(candidate: str, current: str) -> bool:
    candidate_parts, current_parts = parse_version(candidate), parse_version(current)
    width = max(len(candidate_parts), len(current_parts))
    candidate_padded = candidate_parts + (0,) * (width - len(candidate_parts))
    current_padded = current_parts + (0,) * (width - len(current_parts))
    return candidate_padded > current_padded


class UpdateChecker:
    """Checks the configured GitHub repository for a release newer than `current_version`.

    `transport` exists for tests (httpx.MockTransport); production callers omit it.
    """

    def __init__(
        self,
        repo: str,
        current_version: str,
        timeout_seconds: float = 5.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._repo = repo
        self._current_version = current_version
        self._timeout_seconds = timeout_seconds
        self._transport = transport

    async def check(self) -> UpdateCheckResult:
        url = f"{GITHUB_API_BASE_URL}/repos/{self._repo}/releases/latest"
        headers = {
            "Accept": "application/vnd.github+json",
            "User-Agent": f"garagedeployer/{self._current_version}",
        }
        try:
            async with httpx.AsyncClient(
                timeout=self._timeout_seconds, transport=self._transport
            ) as client:
                response = await client.get(url, headers=headers)
        except (httpx.HTTPError, TimeoutError) as exc:
            raise UpdateCheckError(f"could not reach GitHub releases API: {exc}") from exc

        if response.status_code == 404:
            # Repo exists but has no published releases yet -> nothing to update to.
            return UpdateCheckResult(
                current_version=self._current_version,
                latest_version=None,
                update_available=False,
                release_url=None,
                release_notes=None,
            )
        if response.status_code != 200:
            raise UpdateCheckError(
                f"GitHub releases API returned HTTP {response.status_code} for {self._repo}"
            )

        payload = response.json()
        tag_name = str(payload.get("tag_name") or "")
        if not tag_name:
            raise UpdateCheckError("GitHub release payload is missing tag_name")

        latest_version = tag_name.lstrip("vV")
        return UpdateCheckResult(
            current_version=self._current_version,
            latest_version=latest_version,
            update_available=_is_newer(latest_version, self._current_version),
            release_url=payload.get("html_url"),
            release_notes=payload.get("body"),
        )
