import uuid
from datetime import datetime
from sqlalchemy import Column, String, Integer, Float, DateTime, Text, Boolean, ForeignKey, JSON
from sqlalchemy.orm import relationship
from app.database import Base, is_sqlite

if not is_sqlite:
    from sqlalchemy.dialects.postgresql import JSONB
    from pgvector.sqlalchemy import Vector
    JSONType = JSONB
    EmbeddingType = Vector(768)
else:
    JSONType = JSON
    EmbeddingType = JSON

class Document(Base):
    __tablename__ = "documents"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    filename = Column(String(255), nullable=False)
    file_path = Column(String(500), nullable=False)
    file_type = Column(String(50), nullable=False)
    file_size = Column(Integer, default=0)
    page_count = Column(Integer, default=1)
    status = Column(String(50), default="PENDING", index=True)
    raw_text = Column(Text, nullable=True)
    extracted_data = Column(JSONType, nullable=True)
    validation_errors = Column(JSONType, default=list)
    needs_review = Column(Boolean, default=False, index=True)
    processing_time_sec = Column(Float, nullable=True)
    error_message = Column(Text, nullable=True)
    embedding = Column(EmbeddingType, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    logs = relationship("ProcessingLog", back_populates="document", cascade="all, delete-orphan")

class ProcessingLog(Base):
    __tablename__ = "processing_logs"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    document_id = Column(String(36), ForeignKey("documents.id", ondelete="CASCADE"))
    stage = Column(String(100), nullable=False)
    status = Column(String(50), nullable=False)
    details = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    document = relationship("Document", back_populates="logs")