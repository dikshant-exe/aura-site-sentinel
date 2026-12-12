import pytest

from aura.checks.browser import fetch
from aura.checks.headers import header_findings
from aura.checks.lighthouse import median_result
from aura.models import LighthouseResult
from aura.security import UnsafeURLError

SAFE = {
    "content-security-policy": "default-src 'self'; frame-ancestors 'self'",
    "strict-transport-security": "max-age=1", "x-content-type-options": "nosniff",
    "referrer-policy": "no-referrer",
}


def test_hardened_response_is_clean() -> None:
    cookie = "id=1; Secure; HttpOnly; SameSite=Lax"
    assert not header_findings("s", "https://a.test/", SAFE, [cookie], "", [], https=True)


def test_missing_protections_are_reported_without_cookie_values() -> None:
    found = header_findings(
        "s", "https://a.test/", {}, ["session=TOPSECRET"], "", ["http://a.test/x.js"], https=True
    )
    assert {f.rule for f in found} == {
        "missing-csp", "missing-hsts", "missing-nosniff", "missing-frame-protection",
        "missing-referrer-policy", "weak-cookie", "mixed-content",
    }
    assert "TOPSECRET" not in "".join(f.model_dump_json() for f in found)


def test_redirect_to_private_address_is_refused() -> None:
    class Response:
        status = 302
        headers = {"location": "http://127.0.0.1/admin"}

    class Request:
        def get(self, url: str, **_: object) -> Response:
            return Response()

    with pytest.raises(UnsafeURLError):
        fetch(Request(), "http://93.184.216.34/", True)  # type: ignore[arg-type]


def test_median_is_a_real_run() -> None:
    runs = [LighthouseResult(page="/", scores={"performance": s}) for s in (40, 95, 90)]
    chosen = median_result(runs)
    assert (chosen.scores["performance"], chosen.runs) == (90, 3)
    failed = LighthouseResult(page="/", error="boom")
    assert median_result([failed]).error == "boom"


def test_trust_helpers() -> None:
    from aura.checks.trust import is_tracker, is_weak_alt

    assert is_tracker("www.google-analytics.com") and not is_tracker("example.com")
    assert not is_tracker("notgoogle-analytics.com")
    assert is_weak_alt("photo.jpg") and is_weak_alt("IMG_1234") and is_weak_alt("image")
    assert not is_weak_alt("") and not is_weak_alt("A red bicycle leaning on a wall")
