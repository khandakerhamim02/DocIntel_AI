from pydantic import BaseModel, Field
from typing import List, Optional, Any
from datetime import datetime
from uuid import UUID

class LineItem(BaseModel):
    description: Optional[str] = None
    quantity: Optional[float] = None
    unit_price: Optional[float] = None
    amount: Optional[float] = None

class InvoiceExtractionSchema(BaseModel):
    document_type: Optional[str] = "INVOICE"
    invoice_number: Optional[str] = Field(None, description="Unique invoice ID or number. Null if missing.")
    invoice_date: Optional[str] = Field(None, description="Invoice date in YYYY-MM-DD format if possible. Null if missing.")
    supplier_name: Optional[str] = Field(None, description="Vendor or supplier company name. Null if missing.")
    customer_name: Optional[str] = Field(None, description="Billed customer or client name. Null if missing.")
    subtotal: Optional[float] = Field(None, description="Subtotal before tax. Null if missing.")
    tax: Optional[float] = Field(None, description="Total tax/VAT amount. Null if missing.")
    total: Optional[float] = Field(None, description="Grand total amount. Null if missing.")
    currency: Optional[str] = Field(None, description="3-letter currency code e.g. USD, EUR, BDT. Null if missing.")
    line_items: List[LineItem] = Field(default_factory=list)
    uncertain_fields: List[str] = Field(default_factory=list, description="List of field names where OCR/text was ambiguous or low confidence.")

class DocumentCorrectionRequest(BaseModel):
    extracted_data: InvoiceExtractionSchema
    resolved: bool = True

class DocumentResponse(BaseModel):
    id: UUID
    filename: str
    file_type: str
    page_count: int
    status: str
    extracted_data: Optional[dict] = None
    validation_errors: Optional[List[Any]] = []
    needs_review: bool
    processing_time_sec: Optional[float] = None
    error_message: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True
