from sqlalchemy.orm import Session
from app.models.document import Document

def validate_invoice(doc_id: str, file_type: str, extracted: dict, db: Session) -> list:
    errors = []
    if not extracted:
        return [{"code": "EMPTY_EXTRACTION", "severity": "ERROR", "message": "No structured data extracted."}]

    # 1. Required fields check
    required = ["invoice_number", "invoice_date", "supplier_name", "total"]
    for field in required:
        if not extracted.get(field):
            errors.append({
                "code": "MISSING_FIELD",
                "field": field,
                "severity": "WARNING",
                "message": f"Required field '{field}' is missing or unreadable."
            })

    # 2. Line-item math & subtotal/total arithmetic checks
    line_items = extracted.get("line_items") or []
    subtotal = extracted.get("subtotal")
    tax = extracted.get("tax") or 0.0
    total = extracted.get("total")

    if line_items:
        calc_sub = 0.0
        for idx, item in enumerate(line_items):
            qty = item.get("quantity")
            price = item.get("unit_price")
            amt = item.get("amount")
            if qty is not None and price is not None and amt is not None:
                if abs((qty * price) - amt) > 0.05:
                    errors.append({
                        "code": "LINE_ITEM_MATH_ERROR",
                        "field": f"line_items[{idx}]",
                        "severity": "ERROR",
                        "message": f"Line item {idx+1}: {qty} x {price} != {amt}."
                    })
            if amt is not None:
                calc_sub += float(amt)

        if subtotal is not None and abs(calc_sub - float(subtotal)) > 0.05:
            errors.append({
                "code": "SUBTOTAL_MISMATCH",
                "field": "subtotal",
                "severity": "ERROR",
                "message": f"Sum of line items ({round(calc_sub, 2)}) does not match subtotal ({subtotal})."
            })

    if subtotal is not None and total is not None:
        expected_total = float(subtotal) + float(tax)
        if abs(expected_total - float(total)) > 0.05:
            errors.append({
                "code": "TOTAL_MISMATCH",
                "field": "total",
                "severity": "ERROR",
                "message": f"Subtotal ({subtotal}) + Tax ({tax}) = {round(expected_total, 2)}, but Total is {total}."
            })

    # 3. Cross-verification & Fraud / Duplicate Guard across historical documents
    inv_num = extracted.get("invoice_number")
    supplier = (extracted.get("supplier_name") or "").strip().lower()
    other_docs = db.query(Document).filter(Document.id != doc_id, Document.status != "FAILED").all()

    historical_totals = []
    for other in other_docs:
        o_ext = other.extracted_data or {}
        o_inv = o_ext.get("invoice_number")
        o_tot = o_ext.get("total")
        o_sup = (o_ext.get("supplier_name") or "").strip().lower()

        if isinstance(o_tot, (int, float)):
            historical_totals.append(float(o_tot))

        # Same Invoice Number check
        if inv_num and o_inv and str(inv_num).strip().lower() == str(o_inv).strip().lower():
            if other.file_type == file_type:
                errors.append({
                    "code": "DUPLICATE_INVOICE",
                    "field": "invoice_number",
                    "severity": "ERROR",
                    "message": f"Duplicate Alert: Invoice '{inv_num}' already exists in '{other.filename}'."
                })
            elif total is not None and o_tot is not None and abs(float(total) - float(o_tot)) > 0.05:
                errors.append({
                    "code": "CROSS_VERIFICATION_MISMATCH",
                    "field": "total",
                    "severity": "ERROR",
                    "message": f"Cross-file mismatch for '{inv_num}': this file has {total}, while '{other.filename}' has {o_tot}."
                })

        # Fuzzy duplicate: different invoice # but exact same supplier + exact same total
        elif supplier and o_sup and supplier == o_sup and total is not None and o_tot is not None:
            if abs(float(total) - float(o_tot)) < 0.01:
                errors.append({
                    "code": "FUZZY_DUPLICATE_SUSPECT",
                    "field": "total",
                    "severity": "WARNING",
                    "message": f"Potential duplicate billing: Same supplier '{extracted.get('supplier_name')}' and exact amount ({total}) found in '{other.filename}'."
                })

    # 4. Anomaly Price Spike Guard (>3x historical average)
    if total is not None and len(historical_totals) >= 2:
        avg_tot = sum(historical_totals) / len(historical_totals)
        if avg_tot > 0 and float(total) > (avg_tot * 3.0):
            errors.append({
                "code": "ANOMALY_PRICE_SPIKE",
                "field": "total",
                "severity": "WARNING",
                "message": f"Anomaly Alert: Total ({total}) is >3x higher than historical average ({round(avg_tot, 2)})."
            })

    return errors
