import io
import pandas as pd
from sqlalchemy.orm import Session
from app.models.document import Document
from app.services.search_service import search_documents
from app.config import settings

def answer_document_query(query: str, db: Session) -> dict:
    # Retrieve top relevant documents using hybrid search
    matched_docs = search_documents(db, query=query, limit=5, mode="hybrid")
    all_docs = db.query(Document).all()
    if not matched_docs:
        matched_docs = all_docs[:5]

    citations = []
    context_blocks = []
    total_sum = 0.0
    flagged_list = []

    for d in all_docs:
        ext = d.extracted_data or {}
        if isinstance(ext.get("total"), (int, float)):
            total_sum += float(ext["total"])
        if d.validation_errors:
            flagged_list.append(f"{d.filename} ({len(d.validation_errors)} issues)")

    for d in matched_docs:
        ext = d.extracted_data or {}
        citations.append({
            "id": d.id,
            "filename": d.filename,
            "invoice_number": ext.get("invoice_number"),
            "total": ext.get("total"),
            "status": d.status
        })
        context_blocks.append(
            f"Document: {d.filename} | Status: {d.status} | Inv#: {ext.get('invoice_number')} | "
            f"Date: {ext.get('invoice_date')} | Supplier: {ext.get('supplier_name')} | "
            f"Subtotal: {ext.get('subtotal')} | Tax: {ext.get('tax')} | Total: {ext.get('total')} {ext.get('currency') or ''} | "
            f"Errors: {[e.get('code') for e in (d.validation_errors or [])]} | Snippet: {(d.raw_text or '')[:400]}"
        )

    # Use Gemini if API key is configured, otherwise smart analytical fallback
    if settings.GEMINI_API_KEY and not settings.GEMINI_API_KEY.startswith("your_"):
        try:
            from google import genai
            client = genai.Client(api_key=settings.GEMINI_API_KEY)
            prompt = (
                "You are an AI financial document analyst. Answer the user's question strictly based on the provided documents. "
                "Cite specific filenames and invoice numbers.\n\n"
                f"Portfolio Summary: {len(all_docs)} total documents, Combined Total = {round(total_sum, 2)}.\n\n"
                "Retrieved Documents:\n" + "\n".join(context_blocks) + f"\n\nUser Question: {query}"
            )
            res = client.models.generate_content(model="gemini-2.5-flash", contents=prompt)
            return {"answer": res.text, "citations": citations}
        except Exception:
            pass

    q_lower = query.lower()
    if any(w in q_lower for w in ["total", "sum", "amount", "spend", "cost", "কত"]):
        ans = (
            f"Across {len(all_docs)} processed documents, the combined extracted total is {round(total_sum, 2)}. "
            f"Top matched documents include: " + ", ".join(
                f"{c['filename']} (Inv: {c['invoice_number'] or 'N/A'}, Total: {c['total']})" for c in citations[:3]
            ) + "."
        )
    elif any(w in q_lower for w in ["error", "flag", "mismatch", "review", "issue", "ভুল"]):
        ans = (
            f"Currently {len(flagged_list)} document(s) have validation flags requiring review: "
            + (", ".join(flagged_list) if flagged_list else "None — all documents passed validation!")
        )
    else:
        details = "; ".join(
            f"{c['filename']} [Status: {c['status']}, Inv#: {c['invoice_number'] or 'N/A'}, Total: {c['total']}]"
            for c in citations[:3]
        )
        ans = f"Based on your document repository ({len(all_docs)} files), here are the most relevant records: {details}."

    return {"answer": ans, "citations": citations}

def export_documents_to_excel(db: Session) -> bytes:
    docs = db.query(Document).order_by(Document.created_at.desc()).all()
    rows = []
    for d in docs:
        ext = d.extracted_data or {}
        rows.append({
            "Document ID": d.id,
            "Filename": d.filename,
            "Type": d.file_type.upper(),
            "Status": d.status,
            "Invoice Number": ext.get("invoice_number"),
            "Invoice Date": ext.get("invoice_date"),
            "Supplier": ext.get("supplier_name"),
            "Customer": ext.get("customer_name"),
            "Subtotal": ext.get("subtotal"),
            "Tax": ext.get("tax"),
            "Total": ext.get("total"),
            "Currency": ext.get("currency"),
            "Validation Flags": ", ".join(e.get("code", "") for e in (d.validation_errors or [])),
            "Processing Time (s)": d.processing_time_sec,
        })
    df = pd.DataFrame(rows)
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="Extracted_Invoices")
    return buf.getvalue()
