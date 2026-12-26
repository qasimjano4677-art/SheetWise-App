"""Local retrieval over material notes using FastEmbed and FAISS."""
from __future__ import annotations
from pathlib import Path
import re
import hashlib
from typing import Any

DOCS_DIR = Path(__file__).resolve().parent / "docs"
_INDEX: Any = None
_CHUNKS: list[dict] = []
_SIGNATURE: str | None = None
_MODEL: Any = None


def _read_notes() -> tuple[list[dict], str]:
    DOCS_DIR.mkdir(parents=True, exist_ok=True)
    files = sorted(p for p in DOCS_DIR.glob("*.md") if not p.name.startswith("_"))
    chunks: list[dict] = []
    signature_parts: list[str] = []
    for path in files:
        raw = path.read_text(encoding="utf-8")
        signature_parts.append(path.name + raw)
        header, sep, body = raw.partition("---")
        if not sep:
            continue
        meta: dict[str, str] = {}
        for line in header.splitlines():
            if ":" in line:
                key, value = line.split(":", 1)
                meta[key.strip().lower()] = value.strip()
        title = meta.get("title", path.stem)
        url = meta.get("url", "")
        material = meta.get("material", "all").upper()
        paragraphs = [p.strip() for p in re.split(r"\n\s*\n", body.strip()) if p.strip()]
        for paragraph in paragraphs:
            # Split unusually long paragraphs into compact, overlapping word chunks.
            words = paragraph.split()
            for start in range(0, len(words), 110):
                piece = " ".join(words[start:start + 120]).strip()
                if piece:
                    chunks.append({"text": piece, "source": title, "url": url,
                                   "material": material, "score": 0.0})
    signature = hashlib.sha256("\n".join(signature_parts).encode("utf-8")).hexdigest()
    return chunks, signature


def build_index() -> int:
    """Read notes and rebuild the vector index; return the chunk count."""
    global _INDEX, _CHUNKS, _SIGNATURE, _MODEL
    _CHUNKS, _SIGNATURE = _read_notes()
    _INDEX = None
    _MODEL = None
    if not _CHUNKS:
        return 0
    try:
        from fastembed import TextEmbedding
        import faiss
        import numpy as np
        _MODEL = TextEmbedding()
        vectors = np.asarray(list(_MODEL.embed([c["text"] for c in _CHUNKS])), dtype="float32")
        faiss.normalize_L2(vectors)
        _INDEX = faiss.IndexFlatIP(vectors.shape[1])
        _INDEX.add(vectors)
    except Exception:
        # Search remains usable with the built-in lexical fallback if optional
        # native embedding dependencies cannot initialize on this computer.
        _INDEX = None
        _MODEL = None
    return len(_CHUNKS)


def _ensure_index() -> None:
    global _SIGNATURE
    current, signature = _read_notes()
    if _SIGNATURE != signature:
        build_index()


def _terms(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", text.lower()))


def search(question: str, material: str | None = None, k: int = 4) -> list[dict]:
    """Return relevant note chunks with source, URL and relevance score."""
    _ensure_index()
    if not _CHUNKS or not question.strip() or k <= 0:
        return []
    wanted = material.upper() if material else None
    eligible = [i for i, c in enumerate(_CHUNKS)
                if wanted is None or c["material"] in (wanted, "ALL")]
    if not eligible:
        return []

    scored: list[tuple[int, float]] = []
    if _INDEX is not None and _MODEL is not None:
        try:
            import numpy as np
            query_vector = np.asarray(list(_MODEL.embed([question])), dtype="float32")
            import faiss
            faiss.normalize_L2(query_vector)
            scores, indices = _INDEX.search(query_vector, len(_CHUNKS))
            allowed = set(eligible)
            scored = [(int(i), float(s)) for i, s in zip(indices[0], scores[0])
                      if int(i) in allowed and int(i) >= 0]
        except Exception:
            scored = []
    if not scored:
        qterms = _terms(question)
        for i in eligible:
            cterms = _terms(_CHUNKS[i]["text"] + " " + _CHUNKS[i]["source"])
            overlap = len(qterms & cterms)
            score = overlap / max(1, len(qterms))
            if overlap:
                scored.append((i, score))
        scored.sort(key=lambda item: item[1], reverse=True)
    results = []
    for i, score in scored[:k]:
        c = _CHUNKS[i]
        results.append({"text": c["text"], "source": c["source"],
                        "url": c["url"], "score": round(score, 4)})
    return results
