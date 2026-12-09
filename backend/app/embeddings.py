import hashlib
import math
import re
from functools import lru_cache

MODEL = "sentence-transformers/all-MiniLM-L6-v2"
MODEL_REVISION = "c9745ed1d9f207416be6d2e6f8de32d1f16199bf"
DIMENSIONS = 384
WORDS = re.compile(r"[^\W_]+", re.UNICODE)
STOP_WORDS = set("a an and are can do for how i in is it me of on or our the to what when where who with you".split())


def words(text):
    return [word for word in WORDS.findall(text.casefold()) if word not in STOP_WORDS]


@lru_cache(maxsize=1)
def semantic_model():
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(MODEL, revision=MODEL_REVISION)


def demo_vector(text):
    result = [0.0] * DIMENSIONS
    for word in words(text):
        fingerprint = hashlib.blake2b(word.encode(), digest_size=4).digest()
        bucket = int.from_bytes(fingerprint[:2], "big") % DIMENSIONS
        result[bucket] += 1 if fingerprint[2] % 2 else -1
    norm = math.sqrt(sum(value * value for value in result))
    return [value / norm for value in result] if norm else result


def embed(mode, texts):
    if mode == "demo":
        return [demo_vector(text) for text in texts]
    return semantic_model().encode(texts, normalize_embeddings=True).tolist()


def pg_vector(vector):
    return "[" + ",".join(format(value, ".8g") for value in vector) + "]"
