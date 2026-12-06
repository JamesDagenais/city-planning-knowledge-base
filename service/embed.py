"""Embeddings behind a tiny interface: anything with .model, .dim and .embed(texts, input_type) works.

Swapping provider (OpenAI, a local model for data residency) means writing one more class
like this and re-embedding, because vectors from different models aren't comparable.
"""

import os
import time

import httpx


class VoyageEmbedder:
    model = "voyage-4"
    dim = 1024          # must match vector(1024) in db/init/002_schema.sql
    url = "https://api.voyageai.com/v1/embeddings"
    batch_size = 32

    def __init__(self):
        self.client = httpx.Client(headers={"Authorization": f"Bearer {os.environ['VOYAGE_API_KEY']}"}, timeout=60)
        self.tokens_used = 0

    def embed(self, texts: list[str], input_type: str) -> list[list[float]]:
        """input_type is "document" when indexing and "query" when searching.
        Voyage embeds the two slightly differently, which improves question → passage matching."""
        vectors = []
        for i in range(0, len(texts), self.batch_size):
            vectors.extend(self._post(texts[i:i + self.batch_size], input_type))
        return vectors

    def _post(self, batch, input_type):
        for attempt in range(6):
            r = self.client.post(self.url, json={"input": batch, "model": self.model, "input_type": input_type})
            if r.status_code == 429 or r.status_code >= 500:   # rate limited or server hiccup: back off, retry
                time.sleep(min(60, 5 * 2 ** attempt))
                continue
            r.raise_for_status()
            body = r.json()
            self.tokens_used += body["usage"]["total_tokens"]
            return [d["embedding"] for d in sorted(body["data"], key=lambda d: d["index"])]
        r.raise_for_status()
