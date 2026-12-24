"""Paragraph-aware text chunker with configurable size and overlap."""

from __future__ import annotations


def chunk_text(text: str, *, chunk_size: int = 800, overlap: int = 120) -> list[str]:
    """Split *text* into overlapping chunks preserving paragraph boundaries where possible."""
    cleaned = (text or "").strip()
    if not cleaned:
        return []
    if len(cleaned) <= chunk_size:
        return [cleaned]

    step = max(1, chunk_size - min(overlap, chunk_size // 2))
    chunks: list[str] = []
    start = 0
    length = len(cleaned)

    while start < length:
        end = min(length, start + chunk_size)
        if end < length:
            # Prefer breaking on paragraph or sentence boundary
            for sep in ("\n\n", "\n", ". ", "。"):
                pos = cleaned.rfind(sep, start + chunk_size // 2, end)
                if pos != -1:
                    end = pos + len(sep)
                    break
        piece = cleaned[start:end].strip()
        if piece:
            chunks.append(piece)
        if end >= length:
            break
        start = max(start + 1, end - overlap) if end > start + overlap else start + step

    return chunks
