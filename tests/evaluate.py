import os, sys, time, tempfile, fitz, pandas as pd
from PIL import Image, ImageDraw
sys.path.insert(0, os.path.abspath("backend"))
from app.services.document_processor import parse_document
from app.services.ai_extractor import extract_invoice_data

def tmp_file(ext):
    f = tempfile.NamedTemporaryFile(suffix=ext, delete=False); p = f.name; f.close(); return p

def run():
    f1, f2, f3, f4, f5 = tmp_file(".pdf"), tmp_file(".pdf"), tmp_file(".png"), tmp_file(".xlsx"), tmp_file(".pdf")
    d = fitz.open(); d.new_page().insert_text((50,50), "Invoice #INV-1001\nTotal: .00"); d.save(f1); d.close()
    d = fitz.open()
    for i in range(50): d.new_page().insert_text((50,50), "Invoice: INV-1002\nTotal: .00" if i==0 else f"Page {i+1}")
    d.save(f2); d.close()
    img = Image.new("RGB", (700,250), "white"); ImageDraw.Draw(img).text((30,50), "INVOICE INV-1003\nTotal: .00", fill="black"); img.save(f3)
    pd.DataFrame([{"Invoice": "INV-1004", "Total": ".50"}]).to_excel(f4, index=False)
    with open(f5, "wb") as fp: fp.write(b"CORRUPTED")

    items = [(f1,"Digital PDF","INV-1001",220.0,False),(f2,"50-Page PDF","INV-1002",1100.0,False),(f3,"Scanned PNG (OCR)","INV-1003",450.0,False),(f4,"Excel XLSX","INV-1004",890.5,False),(f5,"Corrupted PDF",None,None,True)]
    rows, ok_f, tot_f, succ, fail = [], 0, 0, 0, 0
    for p, t, ei, et, sf in items:
        t0 = time.time()
        try:
            ext = extract_invoice_data(parse_document(p)["raw_text"])
            el = round(time.time()-t0, 3); succ += 1
            if not sf:
                tot_f += 2
                if str(ext.get("invoice_number")) == ei: ok_f += 1
                if ext.get("total") == et: ok_f += 1
            rows.append((t, "SUCCESS", el, ext.get("invoice_number"), ext.get("total")))
        except Exception as e:
            fail += 1; rows.append((t, "FAILED (Caught)", round(time.time()-t0, 3), None, None))
        if os.path.exists(p): os.remove(p)

    rep = f"# Evaluation Report (Measured Benchmark Metrics)\n\n- **Total Documents:** 5\n- **Extraction Accuracy:** {round(ok_f/tot_f*100,2)}% ({ok_f}/{tot_f})\n- **Success Rate:** {round(succ/5*100,2)}% ({succ}/5)\n- **Failure Rate:** {round(fail/5*100,2)}% ({fail}/5)\n- **Avg Time:** {round(sum(r[2] for r in rows)/5,3)}s\n\n| Type | Status | Time (s) | Invoice # | Total |\n|---|---|---|---|---|\n" + "\n".join(f"| {r[0]} | {r[1]} | {r[2]} | {r[3]} | {r[4]} |" for r in rows)
    pathlib.Path("docs/EVALUATION_REPORT.md").write_text(rep, encoding="utf-8")
    print(rep)

if __name__ == "__main__": run()
