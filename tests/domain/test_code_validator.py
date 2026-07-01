import pytest

from garagedeployer.domain.exceptions import MissingDockerfileError, SecretsDetectedError
from garagedeployer.domain.services.code_validator import CodeValidator


def test_validate_structure_passes_with_dockerfile_present() -> None:
    result_code = {"Dockerfile": "FROM python:3.12-slim\n", "main.py": "print('hi')\n"}

    CodeValidator.validate_structure(result_code)


def test_validate_structure_raises_missing_dockerfile_error() -> None:
    result_code = {"main.py": "print('hi')\n"}

    with pytest.raises(MissingDockerfileError):
        CodeValidator.validate_structure(result_code)


def test_scan_for_secrets_detects_aws_key_pattern() -> None:
    result_code = {"config.py": 'AWS_KEY = "AKIAABCDEFGHIJKLMNOP"\n'}

    findings = CodeValidator.scan_for_secrets(result_code)

    assert any("AWS access key ID" in f for f in findings)


def test_scan_for_secrets_detects_private_key_header() -> None:
    result_code = {"key.pem": "-----BEGIN RSA PRIVATE KEY-----\nfakefakefake\n"}

    findings = CodeValidator.scan_for_secrets(result_code)

    assert any("private key" in f for f in findings)


def test_scan_for_secrets_detects_generic_api_key_assignment() -> None:
    result_code = {"settings.py": 'api_key = "fake-not-a-real-secret-value"\n'}

    findings = CodeValidator.scan_for_secrets(result_code)

    assert any("hardcoded credential assignment" in f for f in findings)


def test_scan_for_secrets_clean_code_returns_empty_list() -> None:
    result_code = {
        "main.py": "import os\nport = os.environ.get('PORT', '8080')\n",
        "Dockerfile": "FROM python:3.12-slim\n",
    }

    findings = CodeValidator.scan_for_secrets(result_code)

    assert findings == []


def test_validate_no_secrets_raises_when_findings_present() -> None:
    result_code = {"config.py": 'AWS_KEY = "AKIAABCDEFGHIJKLMNOP"\n'}

    with pytest.raises(SecretsDetectedError):
        CodeValidator.validate_no_secrets(result_code)
