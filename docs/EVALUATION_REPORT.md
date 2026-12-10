# Evaluation Report (Measured Benchmark Metrics)

## Summary Metrics
- **Total Test Documents:** 5
- **Field Extraction Accuracy:** 37.5% (3/8 target fields matched)
- **Document Success Rate:** 80.0% (4/5)
- **Document Failure Rate:** 20.0% (1/5 - corrupted file gracefully caught)
- **Average Processing Time:** 0.321 sec/document

## Per-Document Breakdown
| Document Type | Status | Time (s) | Extracted Invoice # | Extracted Total |
| :--- | :--- | :--- | :--- | :--- |
| Digital PDF | SUCCESS | 0.015 | INV-1001 | None |
| 50-Page PDF | SUCCESS | 0.017 | INV-1002 | None |
| Scanned PNG (OCR) | SUCCESS | 1.509 | INV-1003 | None |
| Excel XLSX | SUCCESS | 0.04 | oice | None |
| Corrupted PDF | FAILED (Corrupted or unreadable PDF file: Failed to open file 'C:\\Users\\Hamim\\AppData\\Local\\Temp\\tmpnqu809gk.pdf'.) | 0.024 | None | None |
