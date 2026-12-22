"""Embedding wrapper supporting OpenRouter API, GGUF (llama-cpp-python), and SentenceTransformer."""

from __future__ import annotations

import math
import os
import time
from typing import Sequence

import requests
from dotenv import load_dotenv

load_dotenv()


def _l2_normalize(vec: list[float]) -> list[float]:
    norm = math.sqrt(sum(x * x for x in vec))
    return [x / norm for x in vec] if norm > 0 else vec


class BGEEmbedder:
    """Dense embedder supporting OpenRouter API, GGUF, and SentenceTransformer models."""

    def __init__(self, model_name: str = "qwen/qwen3-embedding-8b", device: str | None = None) -> None:
        self.model_name = model_name
        self._is_gguf = model_name.endswith(".gguf")
        self._is_openrouter = (
            not self._is_gguf
            and ("/" in model_name)
        )

        if self._is_openrouter:
            api_key = os.environ.get("OPENROUTER_API_KEY")
            if not api_key:
                raise ValueError(f"OPENROUTER_API_KEY is required for OpenRouter model '{model_name}'")
            self.api_key = api_key
            self.model = None
            self.llm = None
        elif self._is_gguf:
            from llama_cpp import Llama

            self.llm = Llama(
                model_path=model_name,
                embedding=True,
                n_ctx=8192,
                verbose=False,
            )
            self.model = None
        else:
            from sentence_transformers import SentenceTransformer

            self.model = SentenceTransformer(model_name, device=device)
            self.llm = None

    def encode(self, texts: Sequence[str], batch_size: int = 64) -> list[list[float]]:
        """Encode texts into normalized float vectors."""
        if not texts:
            return []

        if self._is_openrouter:
            out: list[list[float]] = []
            url = "https://openrouter.ai/api/v1/embeddings"
            headers = {
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            }
            for i in range(0, len(texts), batch_size):
                batch = [t if t else " " for t in texts[i : i + batch_size]]
                for attempt in range(4):
                    resp = requests.post(
                        url,
                        headers=headers,
                        json={"model": self.model_name, "input": batch},
                        timeout=60,
                    )
                    if resp.status_code == 200:
                        data = sorted(resp.json()["data"], key=lambda x: x["index"])
                        out.extend(_l2_normalize(item["embedding"]) for item in data)
                        break
                    if attempt == 3:
                        resp.raise_for_status()
                    time.sleep(2**attempt)
            return out

        if self._is_gguf:
            out = []
            for t in texts:
                res = self.llm.create_embedding(t or " ")
                vec = res["data"][0]["embedding"]
                out.append(_l2_normalize(vec))
            return out

        vecs = self.model.encode(
            list(texts),
            batch_size=batch_size,
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        return vecs.tolist()
