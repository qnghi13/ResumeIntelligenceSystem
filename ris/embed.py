"""Sentence vectors from a local model. No API and, once the model is there, no network."""

import os
from typing import Literal

import numpy as np
from tokenizers import Tokenizer, Truncation

from ris.model_files import ensure_model

# onnxruntime reports usage to Microsoft unless this is set before it is imported
os.environ["ORT_DISABLE_TELEMETRY"] = "1"
import onnxruntime  # noqa: E402

MAX_TOKENS = 512
BATCH = 16
PREFIX = {"e5-small": {"query": "query: ", "passage": "passage: "}}


class Embedder:
    def __init__(self, name: str = "e5-small"):
        folder = ensure_model(name)
        self.name = name
        self._prefix = PREFIX[name]
        # Padding is done below, so truncation is the only setting that matters here
        self._tokenizer = Tokenizer.from_file(str(folder / "tokenizer.json")).compile()
        self._pad_id = self._tokenizer.token_to_id("<pad>")
        self._session = onnxruntime.InferenceSession(
            str(folder / "model.onnx"), providers=["CPUExecutionProvider"]
        )
        self._inputs = {item.name for item in self._session.get_inputs()}
        self.dim = self._session.get_outputs()[0].shape[-1]

    def encode(self, texts: list[str], kind: Literal["query", "passage"]) -> np.ndarray:
        """One row of length 1 per text, so a dot product is the cosine similarity."""
        rows = [np.zeros((0, self.dim), dtype=np.float32)]
        for start in range(0, len(texts), BATCH):
            batch = [self._prefix[kind] + text for text in texts[start : start + BATCH]]
            encoded = self._tokenizer.encode_batch(
                batch, padding=None, truncation=Truncation(max_length=MAX_TOKENS)
            )
            width = max(len(item.ids) for item in encoded)
            ids = np.full((len(batch), width), self._pad_id, dtype=np.int64)
            mask = np.zeros_like(ids)
            for row, item in enumerate(encoded):
                ids[row, : len(item.ids)] = item.ids
                mask[row, : len(item.ids)] = 1
            feed = {"input_ids": ids, "attention_mask": mask, "token_type_ids": np.zeros_like(ids)}
            [hidden] = self._session.run(
                ["last_hidden_state"], {k: v for k, v in feed.items() if k in self._inputs}
            )
            weights = mask[..., None]
            mean = (hidden * weights).sum(axis=1) / weights.sum(axis=1)
            rows.append(mean / np.linalg.norm(mean, axis=1, keepdims=True))
        return np.vstack(rows).astype(np.float32)
