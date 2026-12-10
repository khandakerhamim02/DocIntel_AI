# System Architecture & Database Schema

## Architecture Flow
Next.js UI -> FastAPI REST API -> Background Pipeline (PyMuPDF + RapidOCR + Pandas) -> LLM Structured Extraction (Gemini/OpenAI) -> Math & Cross-Verification Engine -> PostgreSQL (pgvector) / SQLite

## Database Schema
- **documents**: id (PK), filename, file_path, file_type, file_size, page_count, status, raw_text, extracted_data (JSONB), validation_errors (JSONB), needs_review, processing_time_sec, error_message, embedding (Vector 768), created_at, updated_at
- **processing_logs**: id (PK), document_id (FK), stage, status, details, created_at
