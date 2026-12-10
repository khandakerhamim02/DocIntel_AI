import json, re, hashlib
from typing import List
from app.config import settings
from app.models.schemas import InvoiceExtractionSchema

SYSTEM_PROMPT = "You are a strict financial document extraction engine. Extract invoice details into JSON. Never guess missing values; return null."

def fallback_regex_extract(raw_text: str) -> dict:
    inv = re.search(r"\b(INV-[A-Z0-9-]+)\b", raw_text, re.I) or re.search(r"(?:invoice\s*(?:no|number|#|:))[\s#:.-]*([A-Z0-9-]+)", raw_text, re.I)
    dt = re.search(r"(\d{4}-\d{2}-\d{2}|\d{2}/\d{2}/\d{4})", raw_text)
    tot = re.search(r"(?:grand\s*total|total\s*amount|total)[\s:$,]*([\d,]+\.\d{2})", raw_text, re.I)
    sub = re.search(r"(?:subtotal|sub\s*total)[\s:$,]*([\d,]+\.\d{2})", raw_text, re.I)
    tax = re.search(r"(?:tax|vat|gst)[\s:$,]*([\d,]+\.\d{2})", raw_text, re.I)
    if not tot and "=== Sheet:" in raw_text:
        nums = re.findall(r"[\$,]?(\d+\.\d{2})\b", raw_text)
        total_val = float(nums[-1]) if nums else None
    else:
        total_val = float(tot.group(1).replace(",", "")) if tot else None
    return InvoiceExtractionSchema(
        invoice_number=inv.group(1) if inv else None,
        invoice_date=dt.group(1) if dt else None,
        subtotal=float(sub.group(1).replace(",", "")) if sub else None,
        tax=float(tax.group(1).replace(",", "")) if tax else None,
        total=total_val,
        currency="USD" if "$" in raw_text else None,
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
