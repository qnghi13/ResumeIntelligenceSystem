import json
from dataclasses import replace

import httpx2
import pytest

from ris.config import Settings
from ris.llm import BudgetExceeded, ImageInput, LLMClient, LLMUnavailable

KEY = "gsk_super_secret_value"
SCHEMA = {
    "type": "object",
    "properties": {"ok": {"type": "boolean"}},
    "required": ["ok"],
    "additionalProperties": False,
}


def reply(content="hello", prompt=1_000_000, completion=100_000, finish="stop"):
    return httpx2.Response(
        200,
        json={
            "id": "r",
            "object": "chat.completion",
            "created": 0,
            "model": "m",
            "choices": [
                {
                    "index": 0,
                    "finish_reason": finish,
                    "message": {"role": "assistant", "content": content},
                }
            ],
            "usage": {
                "prompt_tokens": prompt,
                "completion_tokens": completion,
                "total_tokens": prompt + completion,
            },
        },
    )


class Server:
    """Plays back HTTP responses and keeps the requests it received."""

    def __init__(self, *responses):
        self.responses = list(responses)
        self.requests = []
        self.sleeps = []

    def handle(self, request):
        self.requests.append(json.loads(request.content))
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response

    def client(self, settings, mode="cache", **kwargs):
        return LLMClient(
            settings,
            mode,
            http_client=httpx2.Client(transport=httpx2.MockTransport(self.handle)),
            sleep=self.sleeps.append,
            **kwargs,
        )


@pytest.fixture
def settings(tmp_path, monkeypatch):
    for name in ("LLM_PROVIDER", "TEXT_MODEL", "VISION_MODEL", "JUDGE_MODEL", "RIS_MAX_COST_USD"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("GROQ_API_KEY", KEY)
    monkeypatch.setenv("RIS_STATE_DIR", str(tmp_path / "state"))
    return Settings.load()


def test_returns_text_and_cost_from_token_prices(settings):
    result = Server(reply("xin chào")).client(settings).complete("text", "sys", "user")

    assert result.text == "xin chào"
    assert result.data is None
    assert result.cost_usd == pytest.approx(0.33 + 0.071)
    assert result.replayed is False


def test_retries_after_429_using_retry_after(settings):
    limited = httpx2.Response(429, headers={"retry-after": "7"}, json={"error": {"message": "x"}})
    server = Server(limited, reply())

    assert server.client(settings).complete("text", "s", "u").text == "hello"
    assert server.sleeps == [7.0]


def test_retries_server_and_connection_errors(settings):
    server = Server(
        httpx2.Response(503, json={"error": {"message": "x"}}), httpx2.ConnectError("down"), reply()
    )

    assert server.client(settings).complete("text", "s", "u").text == "hello"
    assert len(server.sleeps) == 2


def test_long_retry_after_fails_fast(settings):
    server = Server(httpx2.Response(429, headers={"retry-after": "3600"}, json={"error": {}}))

    with pytest.raises(LLMUnavailable, match="3600"):
        server.client(settings).complete("text", "s", "u")
    assert server.sleeps == []


def test_bad_key_is_not_retried(settings):
    server = Server(httpx2.Response(401, json={"error": {"message": "Invalid API Key"}}))

    with pytest.raises(LLMUnavailable, match="401"):
        server.client(settings).complete("text", "s", "u")
    assert len(server.requests) == 1


def test_same_request_hits_cache_once(settings):
    server = Server(reply("first"), reply("other"))
    server.client(settings).complete("text", "s", "u")
    client = server.client(settings)

    again = client.complete("text", "s", "u")
    different = client.complete("text", "s", "another question")

    assert (again.text, again.replayed) == ("first", True)
    assert (different.text, different.replayed) == ("other", False)
    assert (client.replayed_calls, client.live_calls) == (1, 1)


def test_cache_key_uses_image_id_not_pixels(settings):
    server = Server(reply("page text"), reply("second page"))
    client = server.client(settings)

    client.complete("vision", "s", "u", images=[ImageInput(b"pixels A", "cv-sha:1")])
    same_page = client.complete("vision", "s", "u", images=[ImageInput(b"pixels B", "cv-sha:1")])
    next_page = client.complete("vision", "s", "u", images=[ImageInput(b"pixels A", "cv-sha:2")])

    assert same_page.text == "page text"
    assert next_page.text == "second page"


def test_live_mode_ignores_cache(settings):
    server = Server(reply("old"), reply("new"))
    server.client(settings).complete("text", "s", "u")

    assert server.client(settings, "live").complete("text", "s", "u").text == "new"


def test_replay_miss_without_key_raises_LLMUnavailable(settings):
    server = Server()
    client = server.client(replace(settings, api_key=None), "replay")

    with pytest.raises(LLMUnavailable, match="GROQ_API_KEY"):
        client.complete("text", "s", "u")
    assert client.replay_misses == 1
    assert server.requests == []


def test_replay_returns_recorded_cost_and_latency(settings, tmp_path):
    record_dir = tmp_path / "recorded"
    first = (
        Server(reply()).client(settings, "live", record_dir=record_dir).complete("text", "s", "u")
    )
    offline = Server().client(replace(settings, api_key=None), "replay", record_dir=record_dir)

    replayed = offline.complete("text", "s", "u")

    assert replayed.replayed is True
    assert replayed.cost_usd == first.cost_usd > 0
    assert replayed.latency_s == first.latency_s
    assert offline.replay_misses == 0


def test_budget_stops_before_call(settings):
    server = Server(reply(), reply())
    limited = replace(settings, max_cost_usd=0.40)  # one call costs 0.401
    server.client(limited).complete("text", "s", "u1")

    with pytest.raises(BudgetExceeded):  # a new client still knows what was spent
        server.client(limited).complete("text", "s", "u2")
    assert len(server.requests) == 1


def test_schema_request_is_strict_and_parsed(settings):
    server = Server(reply('{"ok": true}'))

    assert server.client(settings).complete("text", "s", "u", schema=SCHEMA).data == {"ok": True}
    sent = server.requests[0]["response_format"]
    assert sent["type"] == "json_schema"
    assert sent["json_schema"]["strict"] is True
    assert sent["json_schema"]["schema"] == SCHEMA


def test_invalid_json_is_retried_once(settings):
    server = Server(reply("not json"), reply('{"ok": true}'))
    client = server.client(settings)

    result = client.complete("text", "s", "u", schema=SCHEMA)

    assert result.data == {"ok": True}
    assert result.cost_usd == pytest.approx(2 * (0.33 + 0.071))  # the failed try was paid too


def test_invalid_json_twice_fails_and_is_not_cached(settings):
    server = Server(reply("not json"), reply("{"), reply('{"ok": true}'))
    client = server.client(settings)

    with pytest.raises(LLMUnavailable, match="JSON"):
        client.complete("text", "s", "u", schema=SCHEMA)
    assert client.complete("text", "s", "u", schema=SCHEMA).data == {"ok": True}


def test_truncated_answer_is_an_error(settings):
    server = Server(reply("half an ans", finish="length"), reply("half", finish="length"))

    with pytest.raises(LLMUnavailable, match="cut off"):
        server.client(settings).complete("text", "s", "u")


def test_api_key_never_in_recorded_files(settings, tmp_path):
    record_dir = tmp_path / "recorded"
    Server(reply()).client(settings, "live", record_dir=record_dir).complete("text", "s", "u")

    written = [p for p in tmp_path.rglob("*") if p.is_file()]
    assert written
    assert all(KEY not in p.read_text(encoding="utf-8") for p in written)
    assert KEY not in repr(settings)


def test_cost_of_a_cut_off_answer_is_included(settings):
    server = Server(reply("half", finish="length"), reply("whole"))

    result = server.client(settings).complete("text", "s", "u")

    assert result.text == "whole"
    assert result.cost_usd == pytest.approx(2 * (0.33 + 0.071))


def test_schema_rejection_keeps_the_provider_message(settings):
    def rejected():
        return httpx2.Response(400, json={"error": {"message": "invalid JSON schema: $defs"}})

    with pytest.raises(LLMUnavailable, match=r"invalid JSON schema: \$defs"):
        Server(rejected(), rejected()).client(settings).complete("text", "s", "u", schema=SCHEMA)
