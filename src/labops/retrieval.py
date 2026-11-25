import hashlib
import math
import re
from collections import Counter
from functools import lru_cache
from sqlalchemy import select, cast
from .database import Chunk, Document


def tokens(text):
    return re.findall(r"[a-z0-9]+", text.lower())


@lru_cache(maxsize=2)
def local_encoder(model, cache):
    from fastembed import TextEmbedding
    return TextEmbedding(model_name=model, cache_dir=cache, threads=2)


class Embedder:
    dimensions = 768

    def __init__(self, settings):
        self.settings = settings
        self.provider = "local-hash-v1" if settings.ai_mode == "offline" else settings.embedding_model
        if settings.ai_mode == "groq":
            self.provider = "fastembed:" + settings.local_embedding_model

    def embed(self, content):
        if self.settings.ai_mode == "gemini":
            from .models import make_client
            from google.genai import types
            client = make_client()
            try:
                response = client.models.embed_content(model=self.settings.embedding_model, contents=content,
                    config=types.EmbedContentConfig(output_dimensionality=768))
                vector = response.embeddings[0].values
            finally:
                client.close()
        elif self.settings.ai_mode == "groq":
            encoder = local_encoder(self.settings.local_embedding_model, str(self.settings.local_embedding_cache))
            vector = next(encoder.embed([content])).tolist()
            if len(vector) != self.dimensions:
                raise ValueError("Local embedding model must produce 768 dimensions")
        else:
            # Deterministic lexical hashing baseline. Not advertised as learned semantic embeddings.
            vector = [0.0] * self.dimensions
            for term, count in Counter(tokens(content)).items():
                digest = hashlib.sha256(term.encode()).digest()
                index = int.from_bytes(digest[:4], "big") % self.dimensions
                vector[index] += count * (1 if digest[4] % 2 else -1)
        length = math.sqrt(sum(x * x for x in vector)) or 1
        return [x / length for x in vector]


class Retriever:
    def __init__(self, db, embedder):
        self.db, self.embedder = db, embedder

    def search(self, session, lab_id, query, limit=6, trace=None):
        def run():
            statement = select(Chunk, Document).join(Document, Document.id == Chunk.document_id).where(
                Chunk.lab_id == lab_id, Document.lab_id == lab_id, Document.active.is_(True),
                Chunk.embedding_provider == self.embedder.provider)
            vector = self.embedder.embed(query)
            if self.db.is_postgres:
                from pgvector.sqlalchemy import Vector
                # Real PostgreSQL vector distance, scoped before ranking.
                statement = statement.order_by(Chunk.embedding.op("<=>")(cast(vector, Vector(768)))).limit(80)
            rows = session.execute(statement).all()
            terms = tokens(query)
            corpus = [tokens(chunk.content) for chunk, _ in rows]
            mean_len = sum(map(len, corpus)) / max(len(corpus), 1)
            ranked = []
            for (chunk, document), words in zip(rows, corpus):
                counts = Counter(words)
                bm25 = 0.0
                for term in set(terms):
                    frequency = sum(term in doc for doc in corpus)
                    idf = math.log(1 + (len(corpus) - frequency + 0.5) / (frequency + 0.5))
                    n = counts[term]
                    bm25 += idf * n * 2.2 / (n + 1.2 * (0.25 + 0.75 * len(words) / max(mean_len, 1)))
                cosine = sum(a * b for a, b in zip(vector, chunk.embedding))
                ranked.append({"chunk_id": chunk.id, "document_id": document.id, "source": document.name,
                    "version": document.version, "page": chunk.page, "quote": chunk.content,
                    "score": round(0.6 * cosine + 0.4 * bm25 / (1 + bm25), 4)})
            return sorted(ranked, key=lambda row: row["score"], reverse=True)[:limit]
        if trace:
            with trace.span("retrieval.hybrid", **{"retrieval.query_length": len(query)}) as attrs:
                result = run()
                attrs["retrieval.result_count"] = len(result)
                trace.emit("retrieval.results", provider=self.embedder.provider, sources=result)
                return result
        return run()
