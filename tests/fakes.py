"""Test doubles shared by several test files."""

import json
import re
import zlib

import numpy as np

from ris.llm import LLMResult
from ris.normalize import fold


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


class FakeEmbedder:
    """Texts that share words are close to each other. Keeps the passages it received."""

    name = "fake"
    dim = 256

    def __init__(self):
        self.passages = []

    def encode(self, texts, kind):
        if kind == "passage":
            self.passages += texts
        vectors = np.zeros((len(texts), self.dim), dtype=np.float32)
        for row, text in enumerate(texts):
            for word in re.findall(r"\w+", fold(text)):
                vectors[row, zlib.crc32(word.encode()) % self.dim] += 1
        lengths = np.linalg.norm(vectors, axis=1, keepdims=True)
        return vectors / np.where(lengths == 0, 1, lengths)
