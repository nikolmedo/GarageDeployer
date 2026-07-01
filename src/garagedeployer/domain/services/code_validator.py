"""CodeValidator: pure domain-level checks on LLM-generated code.

No I/O, no filesystem writes, no network calls. Operates only on the in-memory
`result_code` mapping (relative file path -> file content) produced by a
`CodeGenerator` adapter.
"""

import re
from pathlib import Path

from garagedeployer.domain.exceptions import MissingDockerfileError, SecretsDetectedError

_SECRET_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"AKIA[0-9A-Z]{16}"), "AWS access key ID"),
    (re.compile(r"-----BEGIN (RSA|EC|OPENSSH|DSA|PGP) PRIVATE KEY-----"), "private key"),
    (
        re.compile(
            r"""(?i)(api[_-]?key|secret|token|password)\s*[:=]\s*["'][^"'\s]{8,}["']"""
        ),
        "hardcoded credential assignment",
    ),
    (re.compile(r"sk-[a-zA-Z0-9]{20,}"), "API-key-shaped secret"),
]


class CodeValidator:
    """Structural and security validation of LLM-generated code."""

    @staticmethod
    def validate_structure(result_code: dict[str, str]) -> None:
        """Raise if the generated code has no Dockerfile at any path."""
        if not any(Path(p).name == "Dockerfile" for p in result_code):
            raise MissingDockerfileError("Generated code has no Dockerfile")

    @staticmethod
    def scan_for_secrets(result_code: dict[str, str]) -> list[str]:
        """Return human-readable findings for every apparent hardcoded secret."""
        findings: list[str] = []
        for path, content in result_code.items():
            for pattern, label in _SECRET_PATTERNS:
                if pattern.search(content):
                    findings.append(f"{path}: possible {label}")
        return findings

    @staticmethod
    def validate_no_secrets(result_code: dict[str, str]) -> None:
        """Raise if `scan_for_secrets` finds anything."""
        findings = CodeValidator.scan_for_secrets(result_code)
        if findings:
            raise SecretsDetectedError("; ".join(findings))
