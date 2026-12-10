import os
import sys
import tempfile
import pandas as pd
import fitz
from PIL import Image, ImageDraw
from fastapi.testclient import TestClient

sys.path.insert(0, os.path.abspath("backend"))
from app.main import app
from app.database import init_db, SessionLocal
from app.services.document_processor import parse_document
from app.services.validator import validate_invoice

init_db()
client = TestClient(app)

def create_sample_pdf(path: str, text: str):
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 72), text)
    doc.save(path)
    doc.close()

def create_sample_image(path: str, text: str):
    img = Image.new("RGB", (600, 200), color="white")
    draw = ImageDraw.Draw(img)
    draw.text((20, 40), text, fill="black")
    img.save(path)

def test_pdf_processing_and_multipage():
    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
        doc = fitz.open()
        for i in range(5):
            p = doc.new_page()
            p.insert_text((50, 50), f"Invoice #INV-9001 Page {i+1} Total: .00")
        doc.save(tmp.name)
        doc.close()
        res = parse_document(tmp.name)
        assert res["file_type"] == "pdf"
        assert res["page_count"] == 5
        assert "INV-9001" in res["raw_text"]
    os.remove(tmp.name)

def test_image_ocr_processing():
    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
        create_sample_image(tmp.name, "INVOICE INV-2026 TOTAL 1200.00")
        res = parse_document(tmp.name)
        assert res["file_type"] == "image"
        assert res["ocr_pages"] == 1
        assert len(res["raw_text"]) > 5
    os.remove(tmp.name)

def test_excel_and_csv_parsing():
    with tempfile.NamedTemporaryFile(suffix=".xlsx", delete=False) as tmp:
        df = pd.DataFrame([{"invoice_number": "INV-777", "supplier_name": "Acme Corp", "total": 250.0}])
        df.to_excel(tmp.name, index=False)
        res = parse_document(tmp.name)
        assert res["file_type"] == "excel"
        assert "INV-777" in res["raw_text"]
    os.remove(tmp.name)

def test_corrupted_file_handling():
    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
        tmp.write(b"NOT_A_REAL_PDF_CORRUPTED_BYTES")
        tmp.flush()
        try:
            parse_document(tmp.name)
            assert False, "Should have raised ValueError for corrupted PDF"
        except ValueError as e:
            assert "Corrupted" in str(e)
    os.remove(tmp.name)

def test_validation_rules_math_and_missing():
    db = SessionLocal()
    bad_data = {
        "invoice_number": "INV-ERR-1",
        "invoice_date": None,
        "supplier_name": "Test Vendor",
        "subtotal": 100.0,
        "tax": 10.0,
        "total": 150.0,  # Wrong total (should be 110.0)
        "line_items": [{"description": "Item A", "quantity": 2, "unit_price": 40.0, "amount": 80.0}]
    }
    errors = validate_invoice("dummy-id", "pdf", bad_data, db)
    codes = {e["code"] for e in errors}
    assert "MISSING_FIELD" in codes
    assert "SUBTOTAL_MISMATCH" in codes
    assert "TOTAL_MISMATCH" in codes
    db.close()

def test_api_upload_search_and_correction():
    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
        create_sample_pdf(tmp.name, "Invoice: INV-API-100\nDate: 2026-12-01\nSubtotal: .00\nTax: .00\nTotal: .00")
        with open(tmp.name, "rb") as f:
            resp = client.post("/api/documents/upload", files=[("files", ("test_inv.pdf", f, "application/pdf"))])
        assert resp.status_code == 200
        doc_id = resp.json()[0]["id"]

        # Search
        search_resp = client.get("/api/documents?q=INV-API-100")
        assert search_resp.status_code == 200
        assert any(d["id"] == doc_id for d in search_resp.json())

        # Manual correction
        patch_resp = client.patch(f"/api/documents/{doc_id}/correct", json={
            "extracted_data": {
                "invoice_number": "INV-API-100",
                "invoice_date": "2026-12-01",
                "supplier_name": "Verified Supplier Ltd",
                "customer_name": "Client Inc",
                "subtotal": 100.0,
                "tax": 15.0,
                "total": 115.0,
                "currency": "USD",
                "line_items": [],
                "uncertain_fields": []
            },
            "resolved": True
        })
        assert patch_resp.status_code == 200
        assert patch_resp.json()["status"] == "COMPLETED"
    os.remove(tmp.name)