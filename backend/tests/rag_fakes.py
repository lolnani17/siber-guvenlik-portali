import hashlib
import math
import re

from app.content.models import EMBEDDING_DIMENSIONS


def hashed_embedding(text: str) -> list[float]:
    """Deterministic bag-of-words vector: shared words → higher cosine similarity."""
    vector = [0.0] * EMBEDDING_DIMENSIONS
    for word in re.findall(r"\w+", text.lower()):
        vector[int(hashlib.md5(word.encode()).hexdigest(), 16) % EMBEDDING_DIMENSIONS] += 1.0
    norm = math.sqrt(sum(value * value for value in vector)) or 1.0
    return [value / norm for value in vector]


async def fake_embed(texts, *, settings=None):
    return [hashed_embedding(text) for text in texts]
