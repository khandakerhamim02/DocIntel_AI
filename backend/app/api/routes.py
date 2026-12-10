import os
import shutil
import uuid
from typing import List, Optional
from fastapi import APIRouter, UploadFile, File, Depends, HTTPException, BackgroundTasks, Query
from fastapi.responses import FileResponse, StreamingResponse
import io
from pydantic import BaseModel
from app.services.rag_service import answer_document_query, export_documents_to_excel
from sqlalchemy.orm import Session
from app.database import get_db
from app.config import settings
from app.models.document import Document, ProcessingLog
from app.models.schemas import DocumentResponse, DocumentCorrectionRequest
from app.workers.pipeline import run_document_pipeline, add_log
from app.services.validator import validate_invoice
from app.services.search_service import search_documents

router = APIRouter(prefix="/api", tags=["Documents"])

ALLOWED_EXTENSIONS = {".pdf", ".jpg", ".jpeg", ".png", ".tiff", ".tif", ".xlsx", ".xls", ".csv"}

@router.post("/documents/upload", response_model=List[DocumentResponse])
async def upload_documents(
    background_tasks: BackgroundTasks,
    files: List[UploadFile] = File(...),
    db: Session = Depends(get_db)
):
    os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
    created_docs = []

    for file in files:
        ext = os.path.splitext(file.filename)[1].lower()
        doc_id = str(uuid.uuid4())
        safe_name = f"{doc_id}_{file.filename}"
        dest_path = os.path.join(settings.UPLOAD_DIR, safe_name)

        with open(dest_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)

        file_size = os.path.getsize(dest_path)
        file_type = "pdf" if ext == ".pdf" else ("image" if ext in {".jpg", ".jpeg", ".png", ".tiff", ".tif"} else ("csv" if ext == ".csv" else "excel"))

        doc = Document(
            id=doc_id,
            filename=file.filename,
            file_path=dest_path,
            file_type=file_type,
            file_size=file_size,
            status="PENDING"
        )
        db.add(doc)
        db.commit()
        db.refresh(doc)
        add_log(db, doc_id, "UPLOAD", "QUEUED", f"Uploaded {file.filename} ({file_size} bytes)")

        background_tasks.add_task(run_document_pipeline, doc_id)
        created_docs.append(doc)

    return created_docs

@router.get("/documents", response_model=List[DocumentResponse])
def list_and_search_documents(
    q: Optional[str] = Query(None, description="Keyword or semantic search query"),
    status: Optional[str] = Query(None),
    file_type: Optional[str] = Query(None),
    needs_review: Optional[bool] = Query(None),
    mode: str = Query("hybrid", enum=["keyword", "semantic", "hybrid"]),
    db: Session = Depends(get_db)
):
    return search_documents(db, query=q, status=status, file_type=file_type, needs_review=needs_review, mode=mode)


@router.get("/documents/{doc_id}/file")
def get_document_file(doc_id: str, db: Session = Depends(get_db)):
    doc = db.query(Document).filter(Document.id == doc_id).first()
    if not doc or not os.path.exists(doc.file_path):
        raise HTTPException(status_code=404, detail="Document file not found on disk")
    media_map = {
        "pdf": "application/pdf",
        "image": "image/png",
        "csv": "text/csv",
        "excel": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    }
    return FileResponse(doc.file_path, media_type=media_map.get(doc.file_type, "application/octet-stream"), filename=doc.filename)

@router.get("/documents/{doc_id}")
def get_document_detail(doc_id: str, db: Session = Depends(get_db)):
    doc = db.query(Document).filter(Document.id == doc_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    logs = db.query(ProcessingLog).filter(ProcessingLog.document_id == doc_id).order_by(ProcessingLog.created_at.asc()).all()
    return {
        "document": DocumentResponse.model_validate(doc),
        "raw_text": doc.raw_text,
        "logs": [{"stage": l.stage, "status": l.status, "details": l.details, "created_at": l.created_at} for l in logs]
    }

@router.patch("/documents/{doc_id}/correct", response_model=DocumentResponse)
def manual_correct_document(doc_id: str, payload: DocumentCorrectionRequest, db: Session = Depends(get_db)):
    doc = db.query(Document).filter(Document.id == doc_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    updated_json = payload.extracted_data.model_dump()
    doc.extracted_data = updated_json
    val_errors = validate_invoice(doc_id, doc.file_type, updated_json, db)
    doc.validation_errors = val_errors

    if payload.resolved and not any(e.get("severity") == "ERROR" for e in val_errors):
        doc.needs_review = False
        doc.status = "COMPLETED"
    else:
        doc.needs_review = True
        doc.status = "NEEDS_REVIEW"

    db.commit()
    db.refresh(doc)
    add_log(db, doc_id, "MANUAL_EDIT", doc.status, "User updated extracted fields")
    return doc

@router.post("/documents/{doc_id}/reprocess", response_model=DocumentResponse)
def reprocess_document(doc_id: str, background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    doc = db.query(Document).filter(Document.id == doc_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    doc.status = "PENDING"
    doc.error_message = None
    db.commit()
    db.refresh(doc)
    add_log(db, doc_id, "REPROCESS", "QUEUED", "Reprocessing triggered by user")
    background_tasks.add_task(run_document_pipeline, doc_id)
    return doc

@router.get("/stats")
def get_system_stats(db: Session = Depends(get_db)):
    docs = db.query(Document).all()
    total = len(docs)
    completed = sum(1 for d in docs if d.status == "COMPLETED")
    needs_review = sum(1 for d in docs if d.status == "NEEDS_REVIEW")
    failed = sum(1 for d in docs if d.status == "FAILED")
    processing = sum(1 for d in docs if d.status in ("PENDING", "PROCESSING"))
    times = [d.processing_time_sec for d in docs if d.processing_time_sec is not None]
    avg_time = round(sum(times) / len(times), 3) if times else 0.0

    return {
        "total_documents": total,
        "completed": completed,
        "needs_review": needs_review,
        "failed": failed,
        "processing": processing,
        "success_rate_pct": round(((completed + needs_review) / total) * 100, 2) if total else 0.0,
        "failure_rate_pct": round((failed / total) * 100, 2) if total else 0.0,
        "avg_processing_time_sec": avg_time
    }

class ChatRequest(BaseModel):
    query: str

@router.post("/chat")
def chat_with_documents(req: ChatRequest, db: Session = Depends(get_db)):
    if not req.query.strip():
        raise HTTPException(status_code=400, detail="Query cannot be empty")
    return answer_document_query(req.query.strip(), db)

@router.get("/documents/export/excel")
def download_excel_report(db: Session = Depends(get_db)):
    xlsx_bytes = export_documents_to_excel(db)
    return StreamingResponse(
        io.BytesIO(xlsx_bytes),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": "attachment; filename=DocIntel_AI_Report.xlsx"}
    )
