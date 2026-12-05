import hashlib
import logging
from typing import Any, Dict, List, Optional

import chromadb
from chromadb.config import Settings as ChromaSettings

from app.core.config import settings

logger = logging.getLogger(__name__)

COLLECTION_NAME = "roaddocs_chunks"

_embedder = None
_chroma_client = None


class _FallbackHashEmbedder:
    """Deterministic local fallback embedder if SentenceTransformer model cannot be loaded."""

    dim = 384

    def encode(self, texts: List[str], normalize_embeddings: bool = True) -> List[List[float]]:
        vectors: List[List[float]] = []
        for text in texts:
            vec = [0.0] * self.dim
            for token in text.lower().split():
                h = int(hashlib.sha256(token.encode("utf-8")).hexdigest(), 16)
                idx = h % self.dim
                sign = 1.0 if ((h >> 8) & 1) == 0 else -1.0
                vec[idx] += sign
            if normalize_embeddings:
                norm = sum(x * x for x in vec) ** 0.5
                if norm > 0:
                    vec = [x / norm for x in vec]
            vectors.append(vec)
        return vectors


def get_embedder():
    global _embedder
    if _embedder is not None:
        return _embedder
    try:
        from sentence_transformers import SentenceTransformer

        _embedder = SentenceTransformer(settings.EMBEDDING_MODEL)
        logger.info("Loaded SentenceTransformer model: %s", settings.EMBEDDING_MODEL)
    except Exception as exc:
        logger.warning("Failed to load SentenceTransformer (%s); using deterministic hash embedder.", exc)
        _embedder = _FallbackHashEmbedder()
    return _embedder


def embed_texts(texts: List[str]) -> List[List[float]]:
    if not texts:
        return []
    model = get_embedder()
    vecs = model.encode(texts, normalize_embeddings=True)
    if hasattr(vecs, "tolist"):
        return vecs.tolist()
    return [list(map(float, v)) for v in vecs]


def get_chroma_collection():
    global _chroma_client
    if _chroma_client is None:
        settings.chroma_path.mkdir(parents=True, exist_ok=True)
        _chroma_client = chromadb.PersistentClient(
            path=str(settings.chroma_path),
            settings=ChromaSettings(anonymized_telemetry=False),
        )
    return _chroma_client.get_or_create_collection(
        name=COLLECTION_NAME,
        metadata={"hnsw:space": "cosine"},
    )


def upsert_chunks_to_chroma(records: List[Dict[str, Any]]) -> None:
    """Upsert chunk embeddings and metadata into ChromaDB.
    Uses deterministic chunk IDs so repeated indexing never creates duplicates.
    """
    if not records:
        return
    collection = get_chroma_collection()
    ids = [r["id"] for r in records]
    documents = [r["content"] for r in records]
    metadatas = [r["metadata"] for r in records]
    embeddings = embed_texts(documents)

    batch_size = 100
    for i in range(0, len(ids), batch_size):
        collection.upsert(
            ids=ids[i : i + batch_size],
            documents=documents[i : i + batch_size],
            metadatas=metadatas[i : i + batch_size],
            embeddings=embeddings[i : i + batch_size],
        )


def delete_version_from_chroma(version_id: int) -> None:
    """Remove all embeddings belonging to a specific document version."""
    collection = get_chroma_collection()
    try:
        collection.delete(where={"version_id": int(version_id)})
    except Exception as exc:
        logger.warning("Chroma delete for version_id=%s failed or empty: %s", version_id, exc)


def query_chroma(
    query_text: str,
    authorized_package_ids: List[int],
    top_k: int = 8,
) -> List[Dict[str, Any]]:
    """Query ChromaDB with strict pre-filtering on is_active=True and authorized_package_ids."""
    if not authorized_package_ids:
        return []

    collection = get_chroma_collection()
    total = collection.count()
    if total == 0:
        return []

    query_embedding = embed_texts([query_text])[0]
    where_filter: Dict[str, Any] = {
        "$and": [
            {"is_active": True},
            {"package_id": {"$in": [int(p) for p in authorized_package_ids]}},
        ]
    }

    try:
        results = collection.query(
            query_embeddings=[query_embedding],
            n_results=min(top_k, total),
            where=where_filter,
            include=["documents", "metadatas", "distances"],
        )
    except Exception as exc:
        logger.warning("Chroma query error: %s", exc)
        return []

    hits: List[Dict[str, Any]] = []
    ids = results.get("ids", [[]])[0]
    docs = results.get("documents", [[]])[0]
    metas = results.get("metadatas", [[]])[0]
    dists = results.get("distances", [[]])[0]

    for cid, doc_text, meta, dist in zip(ids, docs, metas, dists):
        # cosine distance in [0, 2] -> similarity in [0, 1]
        sim = max(0.0, 1.0 - float(dist))
        hits.append(
            {
                "chunk_id": cid,
                "content": doc_text,
                "metadata": meta,
                "vector_score": sim,
            }
        )
    return hits
