import json
import re
import hashlib
from typing import Tuple, List
from app.config import settings
from app.models.schemas import InvoiceExtractionSchema

SYSTEM_PROMPT = """You are a strict financial document extraction engine.
Extract invoice details into the exact JSON schema requested.
Rules:
1. NEVER invent, guess, or hallucinate values. If a field is missing or unreadable, return null.
2. Convert dates to YYYY-MM-DD when clearly identifiable.
3. Convert numeric fields (subtotal, tax, total, quantity, unit_price, amount) to pure floats without currency symbols.
4. List any field name in 'uncertain_fields' if the OCR text was blurry, cut off, or ambiguous.
"""

def fallback_regex_extract(raw_text: str) -> dict:
    """Deterministic fallback extractor when no LLM API key is configured."""
    inv_match = re.search(r"(?:invoice|inv)[\s#:.-]*([A-Z0-9-]+)", raw_text, re.I)
    date_match = re.search(r"(\d{4}-\d{2}-\d{2}|\d{2}/\d{2}/\d{4})", raw_text)
    total_match = re.search(r"(?:grand\s*total|total\s*amount|total)[\s:$]*([\d,]+\.\d{2})", raw_text, re.I)
    sub_match = re.search(r"(?:subtotal|sub\s*total)[\s:$]*([\d,]+\.\d{2})", raw_text, re.I)
    tax_match = re.search(r"(?:tax|vat|gst)[\s:$]*([\d,]+\.\d{2})", raw_text, re.I)

    def to_float(m):
        return float(m.group(1).replace(",", "")) if m else None

    return InvoiceExtractionSchema(
        invoice_number=inv_match.group(1) if inv_match else None,
        invoice_date=date_match.group(1) if date_match else None,
        supplier_name=None,
        customer_name=None,
        subtotal=to_float(sub_match),
        tax=to_float(tax_match),
        total=to_float(total_match),
        currency="USD" if "$" in raw_text else None,
        line_items=[],
        uncertain_fields=["supplier_name", "customer_name"]
    ).model_dump()

def extract_invoice_data(raw_text: str) -> dict:
    # Truncate extremely large 1000-page raw text smartly (head + tail) to fit context limits
    if len(raw_text) > 60000:
        text_input = raw_text[:45000] + "\n...[TRUNCATED MIDDLE PAGES]...\n" + raw_text[-15000:]
    else:
        text_input = raw_text

    # Option A: Google Gemini API
    if settings.GEMINI_API_KEY and not settings.GEMINI_API_KEY.startswith("your_"):
        from google import genai
        from google.genai import types
        client = genai.Client(api_key=settings.GEMINI_API_KEY)
        response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=f"{SYSTEM_PROMPT}\n\nDocument Text:\n{text_input}",
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=InvoiceExtractionSchema,
                temperature=0.0,
            ),
        )
        return json.loads(response.text)

    # Option B: OpenAI API
    if settings.OPENAI_API_KEY and not settings.OPENAI_API_KEY.startswith("your_"):
        from openai import OpenAI
        client = OpenAI(api_key=settings.OPENAI_API_KEY)
        completion = client.beta.chat.completions.parse(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": text_input},
            ],
            response_format=InvoiceExtractionSchema,
            temperature=0.0,
        )
        return completion.choices[0].message.parsed.model_dump()

    # Option C: Offline Fallback Extractor (ensures pipeline & tests work without API key)
    return fallback_regex_extract(text_input)

def generate_embedding(text: str) -> List[float]:
    """Generates 768-dim embedding via Gemini API or deterministic hash vector offline."""
    clean_text = text[:8000].strip()
    if settings.GEMINI_API_KEY and not settings.GEMINI_API_KEY.startswith("your_"):
        try:
            from google import genai
            client = genai.Client(api_key=settings.GEMINI_API_KEY)
            res = client.models.embed_content(model="text-embedding-004", contents=clean_text)
            return res.embeddings[0].values
        except Exception:
            pass

    # Deterministic 768-dim normalized bag-of-words hash vector for offline semantic search
    vec = [0.0] * 768
    tokens = re.findall(r"\w+", clean_text.lower())
    for tok in tokens:
        idx = int(hashlib.md5(tok.encode()).hexdigest(), 16) % 768
        vec[idx] += 1.0
    norm = sum(x * x for x in vec) ** 0.5
    return [x / norm for x in vec] if norm > 0 else vec