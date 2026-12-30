"""One door to every LLM call: retries, response recording and replay, cost tracking."""

import base64
import hashlib
import json
import logging
import threading
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import openai

from ris.config import MODELS, ModelSpec, Settings

log = logging.getLogger(__name__)

Role = Literal["vision", "text", "judge"]
Mode = Literal["live", "cache", "replay"]

MAX_ATTEMPTS = 6
MAX_WAIT_S = 90  # a longer retry-after means a daily limit, so waiting is pointless
MAX_OUTPUT_TOKENS = 8192
TIMEOUT_S = 120
RETRY_STATUS = {408, 409, 429, 498, 500, 502, 503, 504}


class LLMUnavailable(RuntimeError):
    """The model gave no usable answer. Callers fall back or report the error."""


class BudgetExceeded(RuntimeError):
    """RIS_MAX_COST_USD is spent. Never swallowed as an ordinary model failure."""


class _BadOutput(Exception):
    def __init__(self, problem: str, cost_usd: float = 0.0):
        super().__init__(problem)
        self.cost_usd = cost_usd


@dataclass(frozen=True)
class ImageInput:
    data: bytes
    # Identifies the page (file hash + page number). Pixels may differ between machines,
    # so they are not part of the recording key.
    cache_id: str
    mime: str = "image/jpeg"


@dataclass(frozen=True)
class LLMResult:
    text: str
    data: dict | None
    cost_usd: float
    latency_s: float
    replayed: bool
    model: str = ""


class LLMClient:
    """Modes: `cache` reuses recorded answers and calls for the rest; `live` always calls;
    `replay` is `cache` that also counts every missing recording. All modes record new answers."""

    def __init__(
        self,
        settings: Settings,
        mode: Mode = "cache",
        record_dir: Path | None = None,
        http_client=None,
        sleep: Callable[[float], None] = time.sleep,
    ):
        self.settings = settings
        self.mode = mode
        self.record_dir = record_dir or settings.state_dir / "cache"
        self.live_calls = 0
        self.replayed_calls = 0
        self.replay_misses = 0
        self.last_headers: dict[str, str] = {}
        self._sleep = sleep
        self._lock = threading.Lock()
        self._ledger = settings.state_dir / "cost.jsonl"
        self._spent = self._read_spent()
        self._api = (
            openai.OpenAI(
                api_key=settings.api_key,
                base_url=settings.base_url,
                max_retries=0,
                timeout=TIMEOUT_S,
                http_client=http_client,
            )
            if settings.api_key
            else None
        )

    def complete(
        self,
        role: Role,
        system: str,
        user: str,
        images: Sequence[ImageInput] = (),
        schema: dict | None = None,
    ) -> LLMResult:
        model = self.settings.models[role]
        spec = MODELS.get(model)
        if spec is None:
            log.warning("no price known for model %s; its cost is counted as 0", model)
            spec = ModelSpec(0.0, 0.0)
        path = self.record_dir / f"{_key(model, spec, system, user, images, schema)}.json"

        if self.mode != "live" and path.exists():
            with self._lock:
                self.replayed_calls += 1
            saved = json.loads(path.read_text(encoding="utf-8"))
            return LLMResult(
                saved["text"],
                saved["data"],
                saved["cost_usd"],
                saved["latency_s"],
                replayed=True,
                model=model,
            )
        if self.mode == "replay":
            with self._lock:
                self.replay_misses += 1
        if self._api is None:
            raise LLMUnavailable(f"no recorded answer and {self.settings.key_name} is not set")

        result = self._call(model, spec, system, user, images, schema)
        _write_atomic(
            path,
            {
                "role": role,
                "model": model,
                "text": result.text,
                "data": result.data,
                "cost_usd": result.cost_usd,
                "latency_s": result.latency_s,
            },
        )
        return result

    def _call(self, model, spec, system, user, images, schema) -> LLMResult:
        request = _request(model, spec, system, user, images, schema)
        started = time.monotonic()
        cost = 0.0
        problem = ""
        for _ in range(2):  # an unusable answer gets one more try
            try:
                text, call_cost = self._send(request, spec)
                cost += call_cost
                data = json.loads(text) if schema else None
            except json.JSONDecodeError:
                problem = "answer is not valid JSON"
                continue
            except _BadOutput as error:
                problem = str(error)
                cost += error.cost_usd
                continue
            return LLMResult(
                text, data, cost, time.monotonic() - started, replayed=False, model=model
            )
        raise LLMUnavailable(f"{model}: {problem}")

    def _send(self, request: dict, spec: ModelSpec) -> tuple[str, float]:
        """Send one request, waiting and retrying on temporary failures."""
        for attempt in range(1, MAX_ATTEMPTS + 1):
            self._check_budget()
            try:
                raw = self._api.chat.completions.with_raw_response.create(**request)
            except openai.APIConnectionError as error:
                reason, wait = f"connection failed: {error}", _backoff(attempt)
            except openai.APIStatusError as error:
                reason = f"HTTP {error.status_code}: {error.message}"
                if error.status_code == 400 and "json" in str(error.body).lower():
                    raise _BadOutput(reason) from error
                if error.status_code not in RETRY_STATUS:
                    raise LLMUnavailable(reason) from error
                wait = _retry_after(error.response.headers) or _backoff(attempt)
                if wait > MAX_WAIT_S:
                    raise LLMUnavailable(f"rate limited for {wait:.0f}s: {reason}") from error
            else:
                self.last_headers = dict(raw.headers)
                response = raw.parse()
                cost = _cost(response.usage, spec)
                self._record_spending(request["model"], cost)
                choice = response.choices[0]
                if choice.finish_reason == "length":
                    raise _BadOutput("answer was cut off at the output limit", cost)
                return choice.message.content or "", cost
            if attempt < MAX_ATTEMPTS:
                log.warning("%s; retrying in %.0fs", reason, wait)
                self._sleep(wait)
        raise LLMUnavailable(f"gave up after {MAX_ATTEMPTS} attempts: {reason}")

    def _check_budget(self) -> None:
        limit = self.settings.max_cost_usd
        if limit is not None and self._spent >= limit:
            raise BudgetExceeded(f"spent ${self._spent:.2f} of RIS_MAX_COST_USD=${limit:.2f}")

    def _record_spending(self, model: str, cost: float) -> None:
        with self._lock:
            self.live_calls += 1
            self._spent += cost
            self._ledger.parent.mkdir(parents=True, exist_ok=True)
            with self._ledger.open("a", encoding="utf-8") as ledger:
                ledger.write(json.dumps({"model": model, "cost_usd": cost}) + "\n")

    def _read_spent(self) -> float:
        if not self._ledger.exists():
            return 0.0
        lines = self._ledger.read_text(encoding="utf-8").splitlines()
        return sum(json.loads(line)["cost_usd"] for line in lines if line)


class Meter:
    """Passes calls on and adds up what one resume or question took."""

    def __init__(self, llm: LLMClient):
        self._llm = llm
        self.cost_usd = 0.0
        self.latency_s = 0.0
        self.models: list[str] = []

    def complete(self, *args, **options) -> LLMResult:
        result = self._llm.complete(*args, **options)
        self.cost_usd += result.cost_usd
        self.latency_s += result.latency_s
        if result.model and result.model not in self.models:
            self.models.append(result.model)
        return result


def _key(model, spec, system, user, images, schema) -> str:
    parts = [model, spec.reasoning_effort, system, user, [i.cache_id for i in images], schema]
    payload = json.dumps(parts, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(payload.encode()).hexdigest()


def _request(model, spec, system, user, images, schema) -> dict:
    content: str | list = user
    if images:
        content = [{"type": "text", "text": user}] + [
            {
                "type": "image_url",
                "image_url": {
                    "url": f"data:{image.mime};base64,{base64.b64encode(image.data).decode()}"
                },
            }
            for image in images
        ]
    request = {
        "model": model,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": content},
        ],
        "temperature": 0,
        "max_completion_tokens": MAX_OUTPUT_TOKENS,
    }
    if spec.reasoning_effort:
        request["reasoning_effort"] = spec.reasoning_effort
    if schema:
        request["response_format"] = {
            "type": "json_schema",
            "json_schema": {"name": "answer", "strict": True, "schema": schema},
        }
    return request


def _cost(usage, spec: ModelSpec) -> float:
    if usage is None:
        return 0.0
    details = usage.prompt_tokens_details
    cached = (details.cached_tokens or 0) if details and spec.cached_price is not None else 0
    fresh = usage.prompt_tokens - cached
    return (
        fresh * spec.input_price
        + cached * (spec.cached_price or 0)
        + usage.completion_tokens * spec.output_price
    ) / 1_000_000


def _retry_after(headers) -> float | None:
    try:
        return float(headers.get("retry-after", ""))
    except ValueError:
        return None


def _backoff(attempt: int) -> float:
    return float(min(2**attempt, 30))


def _write_atomic(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(f".{threading.get_ident()}.tmp")
    temporary.write_text(
        json.dumps(value, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n"
    )
    temporary.replace(path)
