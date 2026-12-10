import os
import fitz
import pandas as pd
from PIL import Image

try:
    import pytesseract
except ImportError:
    pytesseract = None

def _ocr_image(img: Image.Image) -> str:
    if pytesseract is not None:
        try:
            return pytesseract.image_to_string(img, lang="ben+eng")
        except Exception:
            try:
                return pytesseract.image_to_string(img, lang="eng")
            except Exception:
                pass
    try:
        import easyocr
        import numpy as np
        reader = easyocr.Reader(["bn", "en"], gpu=False, verbose=False)
        return "\n".join(reader.readtext(np.array(img), detail=0))
    except Exception:
        return ""

def process_pdf(file_path: str) -> dict:
    try:
        doc = fitz.open(file_path)
    except Exception as e:
        raise ValueError(f"Corrupted or unreadable PDF: {e}")

    page_count = len(doc)
    if page_count == 0:
        raise ValueError("PDF has 0 pages.")

    texts = []
    ocr_pages = 0
    for idx, page in enumerate(doc):
        txt = page.get_text("text").strip()
        if len(txt) < 25:
            pix = page.get_pixmap(dpi=200)
            img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
            ocr_txt = _ocr_image(img).strip()
            if ocr_txt:
                txt = ocr_txt
                ocr_pages += 1
        texts.append(f"--- Page {idx + 1} ---\n{txt}")

    doc.close()
    return {
        "file_type": "pdf",
        "page_count": page_count,
        "ocr_pages": ocr_pages,
        "raw_text": "\n\n".join(texts),
    }

def process_image(file_path: str) -> dict:
    try:
        img = Image.open(file_path)
        text = _ocr_image(img).strip()
    except Exception as e:
        raise ValueError(f"Corrupted or unreadable image: {e}")

    return {
        "file_type": "image",
        "page_count": 1,
        "ocr_pages": 1,
        "raw_text": text,
    }

def process_spreadsheet(file_path: str, ext: str) -> dict:
    try:
        if ext == ".csv":
            df = pd.read_csv(file_path)
            raw = "=== Sheet: CSV ===\n" + df.to_string(index=False)
            pages = 1
        else:
            with pd.ExcelFile(file_path) as xl:
                sheets = []
                for name in xl.sheet_names:
                    df = xl.parse(name)
                    sheets.append(f"=== Sheet: {name} ===\n" + df.to_string(index=False))
                raw = "\n\n".join(sheets)
                pages = len(xl.sheet_names)
    except Exception as e:
        raise ValueError(f"Corrupted or unreadable spreadsheet: {e}")

    return {
        "file_type": "csv" if ext == ".csv" else "excel",
        "page_count": pages,
        "ocr_pages": 0,
        "raw_text": raw,
    }

def parse_document(file_path: str) -> dict:
    ext = os.path.splitext(file_path)[1].lower()
    if ext == ".pdf":
        return process_pdf(file_path)
    elif ext in {".jpg", ".jpeg", ".png", ".tiff", ".tif"}:
        return process_image(file_path)
    elif ext in {".xlsx", ".xls", ".csv"}:
        return process_spreadsheet(file_path, ext)
    else:
        raise ValueError(f"Unsupported file format: {ext}")
