import json, re, hashlib
from typing import List
from app.config import settings
from app.models.schemas import InvoiceExtractionSchema

SYSTEM_PROMPT = (
    "You are a strict bilingual (English & Bengali) financial and identity document extraction engine. "
    "Classify document_type as INVOICE, BANK_STATEMENT, NID_ID_CARD, PURCHASE_ORDER, or RECEIPT, "
    "and extract fields into JSON. Never guess missing values; return null."
)

def detect_document_type(raw_text: str) -> str:
    t = raw_text.lower()
    if any(k in t for k in ["national id", "nid", "date of birth", "জাতীয় পরিচয়", "জন্ম তারিখ", "passport"]):
        return "NID_ID_CARD"
    if any(k in t for k in ["bank statement", "account number", "opening balance", "closing balance", "ব্যাংক স্টেটমেন্ট"]):
        return "BANK_STATEMENT"
    if any(k in t for k in ["purchase order", "p.o.", "po number", "ক্রয় আদেশ"]):
        return "PURCHASE_ORDER"
    if any(k in t for k in ["receipt", "রসিদ", "মেমো"]):
        return "RECEIPT"
    return "INVOICE"

def fallback_regex_extract(raw_text: str) -> dict:
    doc_type = detect_document_type(raw_text)
    inv = (
        re.search(r"\b(INV-[A-Z0-9-]+|PO-[A-Z0-9-]+|NID-[A-Z0-9-]+)\b", raw_text, re.I)
        or re.search(r"(?:invoice|order|account|nid|id|ভাউচার|নং)\s*(?:no|number|#|:)?[\s#:.-]*([A-Z0-9-]{3,})", raw_text, re.I)
    )
    dt = re.search(r"(\d{4}-\d{2}-\d{2}|\d{2}/\d{2}/\d{4})", raw_text)
    tot = re.search(r"(?:grand\s*total|closing\s*balance|total\s*amount|total|সর্বমোট|মোট)[\s:$,৳]*([\d,]+\.\d{2})", raw_text, re.I)
    sub = re.search(r"(?:subtotal|sub\s*total|উপমোট)[\s:$,৳]*([\d,]+\.\d{2})", raw_text, re.I)
    tax = re.search(r"(?:tax|vat|gst|ভ্যাট)[\s:$,৳]*([\d,]+\.\d{2})", raw_text, re.I)

    if not tot and "=== Sheet:" in raw_text:
        nums = re.findall(r"[\$,৳]?(\d+\.\d{2})\b", raw_text)
        total_val = float(nums[-1]) if nums else None
    else:
        total_val = float(tot.group(1).replace(",", "")) if tot else None

    currency = "BDT" if ("৳" in raw_text or "bdt" in raw_text.lower() or "taka" in raw_text.lower()) else ("USD" if "$" in raw_text else None)

    return InvoiceExtractionSchema(
        document_type=doc_type,
        invoice_number=inv.group(1) if inv else None,
        invoice_date=dt.group(1) if dt else None,
        subtotal=float(sub.group(1).replace(",", "")) if sub else None,
        tax=float(tax.group(1).replace(",", "")) if tax else None,
        total=total_val,
        currency=currency,
        uncertain_fields=["supplier_name", "customer_name"]
    ).model_dump()

def extract_invoice_data(raw_text: str) -> dict:
    txt = raw_text[:45000] + "\n...[TRUNCATED]...\n" + raw_text[-15000:] if len(raw_text) > 60000 else raw_text
    if settings.GEMINI_API_KEY and not settings.GEMINI_API_KEY.startswith("your_"):
        from google import genai
        from google.genai import types
        res = genai.Client(api_key=settings.GEMINI_API_KEY).models.generate_content(
            model="gemini-2.5-flash", contents=f"{SYSTEM_PROMPT}\n\n{txt}",
            config=types.GenerateContentConfig(response_mime_type="application/json", response_schema=InvoiceExtractionSchema, temperature=0.0)
        )
        return json.loads(res.text)
    return fallback_regex_extract(txt)

def generate_embedding(text: str) -> List[float]:
    vec = [0.0] * 768
    for tok in re.findall(r"\w+", text[:8000].lower()):
        vec[int(hashlib.md5(tok.encode()).hexdigest(), 16) % 768] += 1.0
    norm = sum(x * x for x in vec) ** 0.5
    return [x / norm for x in vec] if norm > 0 else vec
