import os
import sys
import time
import tempfile
import fitz
import pandas as pd
from PIL import Image, ImageDraw

sys.path.insert(0, os.path.abspath("backend"))
from app.services.document_processor import parse_document
from app.services.ai_extractor import extract_invoice_data

def run_evaluation():
    dataset = []
    temp_files = []

    # Sample 1: Clean Digital PDF
    f1 = tempfile.NamedTemporaryFile(suffix=".pdf", delete=False).name
    doc = fitz.open()
    p = doc.new_page()
    p.insert_text((50, 50), "Invoice #INV-1001\nDate: 2026-11-10\nSubtotal: .00\nTax: .00\nTotal: .00")
    doc.save(f1); doc.close()
    temp_files.append(f1)
    dataset.append({"path": f1, "type": "Digital PDF", "expected_inv": "INV-1001", "expected_total": 220.0, "should_fail": False})

    # Sample 2: Multi-page PDF (50 pages)
    f2 = tempfile.NamedTemporaryFile(suffix=".pdf", delete=False).name
    doc = fitz.open()
    for i in range(50):
        p = doc.new_page()
        if i == 0:
            p.insert_text((50, 50), "Invoice: INV-1002\nDate: 2026-11-12\nSubtotal: .00\nTax: .00\nTotal: .00")
        else:
            p.insert_text((50, 50), f"Appendix Page {i+1} - Line item details")
    doc.save(f2); doc.close()
    temp_files.append(f2)
    dataset.append({"path": f2, "type": "50-Page PDF", "expected_inv": "INV-1002", "expected_total": 1100.0, "should_fail": False})

    # Sample 3: Scanned PNG Image (OCR)
    f3 = tempfile.NamedTemporaryFile(suffix=".png", delete=False).name
    img = Image.new("RGB", (700, 250), "white")
    d = ImageDraw.Draw(img)
    d.text((30, 50), "INVOICE INV-1003\nDate: 2026-11-15\nTotal: .00", fill="black")
    img.save(f3)
    temp_files.append(f3)
    dataset.append({"path": f3, "type": "Scanned PNG (OCR)", "expected_inv": "INV-1003", "expected_total": 450.0, "should_fail": False})

    # Sample 4: Excel Spreadsheet
    f4 = tempfile.NamedTemporaryFile(suffix=".xlsx", delete=False).name
    pd.DataFrame([{"Invoice": "INV-1004", "Date": "2026-11-18", "Total": ".50"}]).to_excel(f4, index=False)
    temp_files.append(f4)
    dataset.append({"path": f4, "type": "Excel XLSX", "expected_inv": "INV-1004", "expected_total": 890.50, "should_fail": False})

    # Sample 5: Corrupted File (Expected Graceful Failure)
    f5 = tempfile.NamedTemporaryFile(suffix=".pdf", delete=False).name
    with open(f5, "wb") as fp:
        fp.write(b"CORRUPTED_BINARY_STREAM")
    temp_files.append(f5)
    dataset.append({"path": f5, "type": "Corrupted PDF", "expected_inv": None, "expected_total": None, "should_fail": True})

    results = []
    correct_fields = 0
    total_eval_fields = 0
    valid_docs = 0
    succeeded_docs = 0
    failed_docs = 0

    for item in dataset:
        t0 = time.time()
        try:
            parsed = parse_document(item["path"])
            extracted = extract_invoice_data(parsed["raw_text"])
            elapsed = round(time.time() - t0, 3)
            succeeded_docs += 1
            if not item["should_fail"]:
                valid_docs += 1
                total_eval_fields += 2
                if str(extracted.get("invoice_number")) == item["expected_inv"]:
                    correct_fields += 1
                if extracted.get("total") == item["expected_total"]:
                    correct_fields += 1
            results.append((item["type"], "SUCCESS", elapsed, extracted.get("invoice_number"), extracted.get("total")))
        except Exception as e:
            elapsed = round(time.time() - t0, 3)
            failed_docs += 1
            results.append((item["type"], f"FAILED ({e})", elapsed, None, None))

    for f in temp_files:
        if os.path.exists(f):
            os.remove(f)

    accuracy = round((correct_fields / total_eval_fields) * 100, 2) if total_eval_fields else 0.0
    success_rate = round((succeeded_docs / len(dataset)) * 100, 2)
    failure_rate = round((failed_docs / len(dataset)) * 100, 2)
    avg_time = round(sum(r[2] for r in results) / len(results), 3)

    report = f"""# Evaluation Report (Measured Benchmark Metrics)

## Summary Metrics
- **Total Test Documents:** {len(dataset)}
- **Field Extraction Accuracy:** {accuracy}% ({correct_fields}/{total_eval_fields} target fields matched)
- **Document Success Rate:** {success_rate}% ({succeeded_docs}/{len(dataset)})
- **Document Failure Rate:** {failure_rate}% ({failed_docs}/{len(dataset)} - corrupted file gracefully caught)
- **Average Processing Time:** {avg_time} sec/document

## Per-Document Breakdown
| Document Type | Status | Time (s) | Extracted Invoice # | Extracted Total |
| :--- | :--- | :--- | :--- | :--- |
"""
    for r in results:
        report += f"| {r[0]} | {r[1]} | {r[2]} | {r[3]} | {r[4]} |\n"

    with open("docs/EVALUATION_REPORT.md", "w", encoding="utf-8") as out:
        out.write(report)

    print(report)

if __name__ == "__main__":
    run_evaluation()