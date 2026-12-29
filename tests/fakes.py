"""Test doubles shared by several test files."""

import json

from ris.llm import LLMResult


class FakeLLM:
    """Returns canned responses in order. A dict becomes `data`, a string becomes `text`,
    an exception is raised. Received calls are kept in `calls`."""

    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def complete(self, role, system, user, images=(), schema=None):
        self.calls.append(
            {"role": role, "system": system, "user": user, "images": images, "schema": schema}
        )
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        is_text = isinstance(response, str)
        return LLMResult(
            text=response if is_text else json.dumps(response, ensure_ascii=False),
            data=None if is_text else response,
            cost_usd=0.0,
            latency_s=0.0,
            replayed=False,
        )
