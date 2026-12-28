"""Local retrieval over material notes using FastEmbed and FAISS."""
from __future__ import annotations
from pathlib import Path
import re
import hashlib
import threading
from typing import Any

from core.units import decimals

DOCS_DIR = Path(__file__).resolve().parent / "docs"
_INDEX: Any = None
_CHUNKS: list[dict] = []
_SIGNATURE: str | None = None
_MODEL: Any = None
_LOCK = threading.Lock()


def _read_notes() -> tuple[list[dict], str]:
    DOCS_DIR.mkdir(parents=True, exist_ok=True)
    files = sorted(p for p in DOCS_DIR.glob("*.md") if not p.name.startswith("_"))
    chunks: list[dict] = []
    signature_parts: list[str] = []
    for path in files:
        raw = path.read_text(encoding="utf-8")
        signature_parts.append(path.name + raw)
        header, sep, body = raw.partition("---")
        body = decimals(body)               # the whole app shows 0.25 inch, not 1/4 inch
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
        # A guide for another job (such as decking) can answer questions, but must not make wall rules.
        applies_to = meta.get("applies_to", "wall").lower()
        paragraphs = [p.strip() for p in re.split(r"\n\s*\n", body.strip()) if p.strip()]
        for paragraph in paragraphs:
            # Split unusually long paragraphs into compact, overlapping word chunks.
            words = paragraph.split()
            for start in range(0, len(words), 110):
                piece = " ".join(words[start:start + 120]).strip()
                if piece:
                    chunks.append({"text": piece, "source": title, "url": url,
                                   "material": material, "applies_to": applies_to, "score": 0.0})
    signature = hashlib.sha256("\n".join(signature_parts).encode("utf-8")).hexdigest()
    return chunks, signature


def _embed(chunks: list[dict], signature: str) -> None:
    """Load the search model and index the notes. If this fails, the word search is used."""
    global _INDEX, _MODEL
    try:
        from fastembed import TextEmbedding
        import faiss
        import numpy as np
        model = _MODEL or TextEmbedding()
        vectors = np.asarray(list(model.embed([c["text"] for c in chunks])), dtype="float32")
        faiss.normalize_L2(vectors)
        index = faiss.IndexFlatIP(vectors.shape[1])
        index.add(vectors)
        if signature == _SIGNATURE:         # the notes did not change while we were working
            _MODEL, _INDEX = model, index
    except Exception:
        pass


def _load_notes() -> bool:
    """Read the notes again if they changed. Returns True when they did."""
    global _INDEX, _CHUNKS, _SIGNATURE
    with _LOCK:
        chunks, signature = _read_notes()
        if signature == _SIGNATURE:
            return False
        _CHUNKS, _SIGNATURE, _INDEX = chunks, signature, None
        return True


def build_index() -> int:
    """Read notes and rebuild the vector index; return the chunk count."""
    _load_notes()
    if _CHUNKS and _INDEX is None:
        _embed(_CHUNKS, _SIGNATURE)
    return len(_CHUNKS)


def _ensure_index() -> None:
    """Use the notes at once. The slow model loads in the background, so nobody waits for it."""
    if _load_notes() and _CHUNKS:
        threading.Thread(target=_embed, args=(_CHUNKS, _SIGNATURE), daemon=True).start()


warm_up = _ensure_index


def notes_version() -> str:
    _ensure_index()
    return _SIGNATURE or ""


_COMMON = set("""a an and any are as at be by can do does for from guide how i in installation is it material
must my of on or panel panels pvc say says sheet should that the this to use used wall what when where which
with wpc you your""".split())


def _terms(text: str) -> set[str]:
    """Useful words only, with a simple plural rule, for the search that needs no AI model."""
    words = re.findall(r"[a-z0-9]+", text.lower())
    return {w[:-1] if len(w) > 3 and w.endswith("s") else w for w in words if w not in _COMMON}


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
                        "url": c["url"], "applies_to": c["applies_to"], "score": round(score, 4)})
    return results
