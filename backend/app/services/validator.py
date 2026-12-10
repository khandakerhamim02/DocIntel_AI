from typing import List, Dict, Any
from sqlalchemy.orm import Session
from app.models.document import Document

TOLERANCE = 0.05  # Allowed floating point rounding tolerance

def validate_invoice(doc_id: str, file_type: str, data: Dict[str, Any], db: Session) -> List[Dict[str, str]]:
    errors = []
    if not data:
        return [{"code": "EMPTY_EXTRACTION", "severity": "ERROR", "message": "No structured data extracted."}]

    # 1. Missing Critical Fields Check
    required_fields = ["invoice_number", "invoice_date", "supplier_name", "total"]
    for field in required_fields:
        val = data.get(field)
        if val is None or (isinstance(val, str) and not val.strip()):
            errors.append({
                "code": "MISSING_FIELD",
                "field": field,
                "severity": "ERROR",
                "message": f"Required field '{field}' is missing or null."
            })

    # 2. Uncertain Fields Flagged by AI
    for u_field in data.get("uncertain_fields", []):
        errors.append({
            "code": "LOW_CONFIDENCE",
            "field": u_field,
            "severity": "WARNING",
            "message": f"Field '{u_field}' marked uncertain due to low text/OCR clarity."
        })

    # 3. Numeric & Arithmetic Validation (Line Items -> Subtotal -> Tax -> Total)
    subtotal = data.get("subtotal")
    tax = data.get("tax") or 0.0
    total = data.get("total")
    line_items = data.get("line_items") or []

    if total is not None and total < 0:
        errors.append({"code": "NEGATIVE_AMOUNT", "field": "total", "severity": "ERROR", "message": "Total amount cannot be negative."})

    if line_items:
        calc_line_sum = 0.0
        for idx, item in enumerate(line_items):
            qty = item.get("quantity")
            price = item.get("unit_price")
            amt = item.get("amount")
            if qty is not None and price is not None and amt is not None:
                if abs((qty * price) - amt) > TOLERANCE:
                    errors.append({
                        "code": "LINE_ITEM_MATH_MISMATCH",
                        "field": f"line_items[{idx}]",
                        "severity": "ERROR",
                        "message": f"Item '{item.get('description')}': qty({qty}) * unit_price({price}) != amount({amt})."
                    })
            if amt is not None:
                calc_line_sum += amt

        if subtotal is not None and calc_line_sum > 0:
            if abs(calc_line_sum - subtotal) > TOLERANCE:
                errors.append({
                    "code": "SUBTOTAL_MISMATCH",
                    "field": "subtotal",
                    "severity": "ERROR",
                    "message": f"Sum of line items ({calc_line_sum:.2f}) does not match subtotal ({subtotal:.2f})."
                })

    if subtotal is not None and total is not None:
        expected_total = subtotal + tax
        if abs(expected_total - total) > TOLERANCE:
            errors.append({
                "code": "TOTAL_MISMATCH",
                "field": "total",
                "severity": "ERROR",
                "message": f"Subtotal ({subtotal:.2f}) + Tax ({tax:.2f}) = {expected_total:.2f}, but extracted total is {total:.2f}."
            })

    # 4. Duplicate Invoice & Cross-Verification (PDF <-> PDF and PDF <-> Excel/CSV)
    inv_num = data.get("invoice_number")
    if inv_num:
        existing_docs = db.query(Document).filter(
            Document.id != doc_id,
            Document.status.in_(["COMPLETED", "NEEDS_REVIEW"])
        ).all()

        for other in existing_docs:
            other_data = other.extracted_data or {}
            if str(other_data.get("invoice_number", "")).strip().lower() == str(inv_num).strip().lower():
                # Same format -> Duplicate Invoice Warning
                if other.file_type == file_type:
                    errors.append({
                        "code": "DUPLICATE_INVOICE",
                        "field": "invoice_number",
                        "severity": "ERROR",
                        "message": f"Duplicate invoice '{inv_num}' already exists in {file_type.upper()} file '{other.filename}'."
                    })
                # Different format (e.g., PDF vs Excel/CSV) -> Cross-Verification
                other_total = other_data.get("total")
                if total is not None and other_total is not None and abs(float(total) - float(other_total)) > TOLERANCE:
                    errors.append({
                        "code": "CROSS_VERIFICATION_MISMATCH",
                        "field": "total",
                        "severity": "ERROR",
                        "message": f"Cross-verification failed for '{inv_num}': this {file_type.upper()} has total {total}, while {other.file_type.upper()} '{other.filename}' has {other_total}."
                    })
                other_supplier = (other_data.get("supplier_name") or "").strip().lower()
                curr_supplier = (data.get("supplier_name") or "").strip().lower()
                if other_supplier and curr_supplier and other_supplier != curr_supplier:
                    errors.append({
                        "code": "CROSS_VERIFICATION_SUPPLIER_MISMATCH",
                        "field": "supplier_name",
                        "severity": "WARNING",
                        "message": f"Supplier mismatch for '{inv_num}': '{data.get('supplier_name')}' vs '{other_data.get('supplier_name')}' in '{other.filename}'."
                    })

    return errors