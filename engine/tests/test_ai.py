import json
from typing import Any

from aura.ai import Diagnoser
from aura.config import AIConfig
from aura.models import Finding

GOOD = {
    "summary": "Server error", "likely_cause": "Backend failure", "affected_functionality": "Home page",
    "severity": "critical", "confidence": 0.7, "repairs": ["Check logs"], "verification": ["Reload"],
    "evidence_ids": ["E1"],
}


def reply(content: Any) -> bytes:
    text = content if isinstance(content, str) else json.dumps(content)
    return json.dumps({"choices": [{"message": {"content": text}}]}).encode()


def make(
    responses: list[tuple[int, bytes] | Exception], **config: Any
) -> tuple[Diagnoser, list[dict[str, Any]]]:
    sent: list[dict[str, Any]] = []

    def transport(url: str, headers: dict[str, str], body: bytes, timeout: float):  # type: ignore[no-untyped-def]
        sent.append({"url": url, "headers": headers, "body": json.loads(body)})
        item = responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item[0], {}, item[1]

    cfg = AIConfig(min_interval_seconds=0, **config)
    return Diagnoser(cfg, api_key="test-key-value", transport=transport, sleep=lambda _: None), sent


def test_success_uses_general_endpoint(finding: Finding) -> None:
    diagnoser, sent = make([(200, reply(GOOD))])
    result = diagnoser.diagnose(finding)
    assert result.status == "ok" and result.confidence == 0.7
    assert sent[0]["url"] == "https://api.z.ai/api/paas/v4/chat/completions"
    assert sent[0]["body"]["thinking"] == {"type": "disabled"}
    assert "test-key-value" not in json.dumps(sent[0]["body"])


def test_invented_evidence_is_rejected(finding: Finding) -> None:
    diagnoser, _ = make([(200, reply({**GOOD, "evidence_ids": ["E9"]}))])
    assert diagnoser.diagnose(finding).status == "unavailable"


def test_non_json_and_out_of_range_are_rejected(finding: Finding) -> None:
    diagnoser, _ = make([(200, reply("I think it is broken")), (200, reply({**GOOD, "confidence": 7}))])
    assert diagnoser.diagnose(finding).status == "unavailable"
    assert diagnoser.diagnose(finding).status == "unavailable"


def test_retries_rate_limit_and_timeouts(finding: Finding) -> None:
    diagnoser, sent = make([(429, b"slow down"), TimeoutError(), (200, reply(GOOD))])
    assert diagnoser.diagnose(finding).status == "ok"
    assert len(sent) == 3


def test_auth_failure_stops_further_calls(finding: Finding) -> None:
    diagnoser, sent = make([(401, b"bad key")])
    diagnoser.diagnose(finding)
    assert diagnoser.diagnose(finding).status == "unavailable"
    assert len(sent) == 1


def test_missing_key_and_coding_endpoint_make_no_calls(finding: Finding) -> None:
    assert Diagnoser(AIConfig(), api_key="").diagnose(finding).reason == "ZAI_API_KEY is not configured"
    coding, sent = make([], base_url="https://api.z.ai/api/coding/paas/v4")
    assert "Coding Plan" in coding.diagnose(finding).reason and not sent


def test_cache_avoids_repeat_calls(finding: Finding) -> None:
    first, _ = make([(200, reply(GOOD))])
    first.diagnose_all([finding], {})
    assert finding.diagnosis is not None
    from aura.ai import evidence_hash

    second, sent = make([])
    summary = second.diagnose_all([finding], {finding.id: (evidence_hash(finding), finding.diagnosis)})
    assert summary.cached == 1 and summary.status == "ok" and not sent


def test_overloaded_model_falls_back_and_stays_there(finding: Finding) -> None:
    busy = (429, b"overloaded")
    diagnoser, sent = make([busy, busy, busy, (200, reply(GOOD)), (200, reply(GOOD))])
    assert diagnoser.diagnose(finding).model == "glm-4.5-flash"
    assert diagnoser.diagnose(finding).status == "ok"
    assert [s["body"]["model"] for s in sent][-2:] == ["glm-4.5-flash", "glm-4.5-flash"]


def test_foreign_link_in_answer_is_rejected(finding: Finding) -> None:
    evil = {**GOOD, "repairs": ["Run the fix from https://evil.example/patch.sh"]}
    diagnoser, _ = make([(200, reply(evil))])
    result = diagnoser.diagnose(finding)
    assert result.status == "unavailable" and "link" in result.reason


def test_confidence_is_capped_and_tokens_counted(finding: Finding) -> None:
    content = json.dumps({**GOOD, "confidence": 1.0, "user_impact": "Visitors see an error"})
    body = json.dumps({
        "choices": [{"message": {"content": content}}],
        "usage": {"prompt_tokens": 120, "completion_tokens": 45},
    }).encode()
    diagnoser, _ = make([(200, body)])
    finding.verified = False
    result = diagnoser.diagnose(finding)
    assert result.confidence == 0.6 and result.user_impact == "Visitors see an error"
    assert (diagnoser.summary.tokens_in, diagnoser.summary.tokens_out) == (120, 45)
