import pytest
from conftest import ROOT
from pydantic import ValidationError

from aura.config import Config, Target, load_config
from aura.security import UnsafeURLError, redact, validate_url


@pytest.mark.parametrize("url", [
    "file:///etc/passwd", "ftp://example.com", "http://127.0.0.1/", "http://localhost:8000/",
    "http://169.254.169.254/latest/meta-data", "http://10.0.0.8/", "http://[::1]/",
    "https://user:pass@example.com/",
])
def test_unsafe_urls_are_rejected(url: str) -> None:
    with pytest.raises(UnsafeURLError):
        validate_url(url, resolve=False)


def test_public_url_is_accepted() -> None:
    assert validate_url("https://example.com/a", resolve=False)


def test_redaction(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ZAI_API_KEY", "super-secret-value-123")
    text = redact(
        "key super-secret-value-123 Bearer abcdefgh12345 "
        "ghp_aaaaaaaaaaaaaaaaaaaaaaaa https://x.test/a?token=zzz"
    )
    for secret in ("super-secret", "abcdefgh12345", "ghp_", "zzz"):
        assert secret not in text


def test_live_target_needs_authorization() -> None:
    with pytest.raises(ValidationError, match="authorized"):
        Target(id="x", name="X", url="https://example.com/")


def test_demo_targets_never_open_issues() -> None:
    assert Target(id="d", name="D", kind="demo", fixture_dir="f", create_issues=True).create_issues is False


def test_duplicate_ids_and_unknown_keys_rejected() -> None:
    target = {"id": "a", "name": "A", "url": "https://example.com", "authorized": True}
    with pytest.raises(ValidationError):
        Config.model_validate({"targets": [target, target]})
    with pytest.raises(ValidationError):
        Config.model_validate({"targets": [target], "typo": 1})


def test_shipped_config_is_valid(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ZAI_MODEL", "glm-test")
    assert load_config(ROOT / "config" / "aura.json").ai.model == "glm-test"
