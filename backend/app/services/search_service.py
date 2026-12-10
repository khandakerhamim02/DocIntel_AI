import math
from typing import List, Optional
from sqlalchemy.orm import Session
from sqlalchemy import or_
from app.models.document import Document
from app.services.ai_extractor import generate_embedding

def cosine_similarity(v1: List[float], v2: List[float]) -> float:
    if not v1 or not v2 or len(v1) != len(v2):
        return 0.0
    dot = sum(a * b for a, b in zip(v1, v2))
    n1 = math.sqrt(sum(a * a for a in v1))
    n2 = math.sqrt(sum(b * b for b in v2))
    return dot / (n1 * n2) if n1 and n2 else 0.0

def search_documents(
    db: Session,
    query: Optional[str] = None,
    status: Optional[str] = None,
    file_type: Optional[str] = None,
    needs_review: Optional[bool] = None,
    mode: str = "hybrid",  # keyword, semantic, hybrid
    limit: int = 50
) -> List[Document]:
    q = db.query(Document)

    if status:
        q = q.filter(Document.status == status.upper())
    if file_type:
        q = q.filter(Document.file_type == file_type.lower())
    if needs_review is not None:
        q = q.filter(Document.needs_review == needs_review)

    docs = q.order_by(Document.created_at.desc()).all()
    if not query or not query.strip():
        return docs[:limit]

    kw = query.strip().lower()
    query_vec = generate_embedding(kw) if mode in ("semantic", "hybrid") else None

    scored = []
    for doc in docs:
        haystack = f"{doc.filename} {doc.raw_text or ''} {str(doc.extracted_data or '')}".lower()
        kw_score = 1.0 if kw in haystack else 0.0
        sem_score = cosine_similarity(query_vec, doc.embedding) if (query_vec and doc.embedding) else 0.0

        if mode == "keyword" and kw_score > 0:
            scored.append((kw_score, doc))
        elif mode == "semantic" and sem_score > 0.15:
            scored.append((sem_score, doc))
        elif mode == "hybrid" and (kw_score > 0 or sem_score > 0.15):
            scored.append((kw_score * 0.6 + sem_score * 0.4, doc))

    scored.sort(key=lambda x: x[0], reverse=True)
    return [item[1] for item in scored[:limit]]