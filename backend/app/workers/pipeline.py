import time
from sqlalchemy.orm import Session
from app.database import SessionLocal
from app.models.document import Document, ProcessingLog
from app.services.document_processor import parse_document
from app.services.ai_extractor import extract_invoice_data, generate_embedding
from app.services.validator import validate_invoice

def add_log(db: Session, doc_id: str, stage: str, status: str, details: str = ""):
    log = ProcessingLog(document_id=doc_id, stage=stage, status=status, details=details)
    db.add(log)
    db.commit()

def run_document_pipeline(doc_id: str):
    db = SessionLocal()
    start_time = time.time()
    try:
        doc = db.query(Document).filter(Document.id == doc_id).first()
        if not doc:
            return

        doc.status = "PROCESSING"
        doc.error_message = None
        db.commit()
        add_log(db, doc_id, "PIPELINE_START", "STARTED", f"Processing {doc.filename}")

        # Stage 1: Parse & OCR
        parsed = parse_document(doc.file_path)
        doc.file_type = parsed["file_type"]
        doc.page_count = parsed["page_count"]
        doc.raw_text = parsed["raw_text"]
        db.commit()
        add_log(db, doc_id, "PARSING_OCR", "COMPLETED", f"Pages: {parsed['page_count']}, OCR pages: {parsed['ocr_pages']}")

        # Stage 2: AI Structured Extraction
        structured_json = extract_invoice_data(doc.raw_text)
        doc.extracted_data = structured_json
        db.commit()
        add_log(db, doc_id, "AI_EXTRACTION", "COMPLETED", "Structured JSON extracted")

        # Stage 3: Semantic Embedding Generation
        search_corpus = f"{doc.filename} {structured_json.get('supplier_name', '')} {structured_json.get('customer_name', '')} {structured_json.get('invoice_number', '')} {doc.raw_text[:2000]}"
        doc.embedding = generate_embedding(search_corpus)
        db.commit()

        # Stage 4: Validation & Cross-Verification
        val_errors = validate_invoice(doc_id, doc.file_type, structured_json, db)
        doc.validation_errors = val_errors
        has_critical = any(e.get("severity") in ("ERROR", "WARNING") for e in val_errors)
        doc.needs_review = has_critical
        doc.status = "NEEDS_REVIEW" if has_critical else "COMPLETED"
        doc.processing_time_sec = round(time.time() - start_time, 3)
        db.commit()
        add_log(db, doc_id, "VALIDATION", doc.status, f"Found {len(val_errors)} validation flags")

    except Exception as e:
        db.rollback()
        doc = db.query(Document).filter(Document.id == doc_id).first()
        if doc:
            doc.status = "FAILED"
            doc.error_message = str(e)
            doc.processing_time_sec = round(time.time() - start_time, 3)
            db.commit()
            add_log(db, doc_id, "PIPELINE_ERROR", "FAILED", str(e))
    finally:
        db.close()