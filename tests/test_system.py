import os, sys, uuid, tempfile, fitz, pandas as pd
from PIL import Image, ImageDraw
from fastapi.testclient import TestClient
sys.path.insert(0, os.path.abspath("backend"))
from app.main import app
from app.database import init_db, SessionLocal
from app.services.document_processor import parse_document
from app.services.validator import validate_invoice

init_db()
client = TestClient(app)

def tmp_file(ext):
    f = tempfile.NamedTemporaryFile(suffix=ext, delete=False); p = f.name; f.close(); return p

def test_pdf_multipage():
    p = tmp_file(".pdf")
    try:
        doc = fitz.open()
        for i in range(5): doc.new_page().insert_text((50, 50), f"Invoice #INV-9001 Page {i+1} Total: .00")
        doc.save(p); doc.close()
        res = parse_document(p)
        assert res["page_count"] == 5 and "INV-9001" in res["raw_text"]
    finally:
        if os.path.exists(p): os.remove(p)

def test_image_ocr():
    p = tmp_file(".png")
    try:
        img = Image.new("RGB", (600, 200), "white")
        ImageDraw.Draw(img).text((20, 40), "INVOICE INV-2026 TOTAL 1200.00", fill="black")
        img.save(p)
        assert parse_document(p)["ocr_pages"] == 1
    finally:
        if os.path.exists(p): os.remove(p)

def test_excel_parsing():
    p = tmp_file(".xlsx")
    try:
        pd.DataFrame([{"invoice_number": "INV-777", "total": 250.0}]).to_excel(p, index=False)
        assert "INV-777" in parse_document(p)["raw_text"]
    finally:
        if os.path.exists(p): os.remove(p)

def test_corrupted_file():
    p = tmp_file(".pdf")
    try:
        with open(p, "wb") as f: f.write(b"BAD_PDF_BYTES")
        try: parse_document(p); assert False
        except ValueError: assert True
    finally:
        if os.path.exists(p): os.remove(p)

def test_validation_math():
    db = SessionLocal()
    bad = {"invoice_number": "INV-1", "invoice_date": None, "supplier_name": "V", "subtotal": 100.0, "tax": 10.0, "total": 150.0, "line_items": [{"quantity": 2, "unit_price": 40.0, "amount": 80.0}]}
    codes = {e["code"] for e in validate_invoice("x", "pdf", bad, db)}
    assert {"MISSING_FIELD", "SUBTOTAL_MISMATCH", "TOTAL_MISMATCH"}.issubset(codes)
    db.close()

def test_api_flow():
    inv_id = f"INV-API-{uuid.uuid4().hex[:6].upper()}"
    p = tmp_file(".pdf")
    try:
        doc = fitz.open(); doc.new_page().insert_text((72, 72), "Invoice: {inv_id}\nDate: 2026-12-01\nSubtotal: .00\nTax: .00\nTotal: .00")
        doc.save(p); doc.close()
        with open(p, "rb") as f: r = client.post("/api/documents/upload", files=[("files", ("t.pdf", f, "application/pdf"))])
        assert r.status_code == 200
        did = r.json()[0]["id"]
        pr = client.patch(f"/api/documents/{did}/correct", json={"extracted_data": {"invoice_number": inv_id, "invoice_date": "2026-12-01", "supplier_name": "S", "customer_name": "C", "subtotal": 100.0, "tax": 15.0, "total": 115.0, "currency": "USD", "line_items": [], "uncertain_fields": []}, "resolved": True})
        assert pr.json()["status"] == "COMPLETED"
    finally:
        if os.path.exists(p): os.remove(p)
