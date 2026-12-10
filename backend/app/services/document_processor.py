import os
import io
import fitz  # PyMuPDF
import pandas as pd
import numpy as np
from PIL import Image, ImageOps, ImageEnhance
from rapidocr_onnxruntime import RapidOCR

# Lazy-load OCR engine to save memory until needed
_ocr_engine = None

def get_ocr_engine():
    global _ocr_engine
    if _ocr_engine is None:
        _ocr_engine = RapidOCR()
    return _ocr_engine

def preprocess_image(pil_img: Image.Image) -> np.ndarray:
    """Enhance poor quality / low-contrast scanned images before OCR."""
    img = pil_img.convert("L")  # Grayscale
    img = ImageOps.autocontrast(img)
    img = ImageEnhance.Contrast(img).enhance(1.5)
    img = ImageEnhance.Sharpness(img).enhance(1.3)
    return np.array(img)

def run_ocr_on_image(pil_img: Image.Image) -> str:
    ocr = get_ocr_engine()
    processed_np = preprocess_image(pil_img)
    result, _ = ocr(processed_np)
    if not result:
        return ""
    lines = [line[1] for line in result if len(line) >= 2]
    return "\n".join(lines)

def process_pdf(file_path: str) -> dict:
    """Handles digital & scanned PDFs up to 1000+ pages efficiently."""
    try:
        doc = fitz.open(file_path)
    except Exception as e:
        raise ValueError(f"Corrupted or unreadable PDF file: {str(e)}")

    if doc.is_encrypted:
        doc.close()
        raise ValueError("PDF is password-protected / encrypted.")

    page_count = len(doc)
    if page_count == 0:
        doc.close()
        raise ValueError("PDF contains 0 pages.")

    extracted_pages = []
    ocr_pages_count = 0

    for page_num in range(page_count):
        page = doc.load_page(page_num)
        text = page.get_text("text").strip()

        # Fallback to OCR if page has almost no selectable digital text
        if len(text) < 30:
            pix = page.get_pixmap(dpi=150)
            img = Image.open(io.BytesIO(pix.tobytes("png")))
            ocr_text = run_ocr_on_image(img).strip()
            if ocr_text:
                text = f"[OCR Page {page_num + 1}]\n{ocr_text}"
                ocr_pages_count += 1
        else:
            text = f"[Page {page_num + 1}]\n{text}"

        if text:
            extracted_pages.append(text)

    doc.close()
    full_text = "\n\n".join(extracted_pages)
    if not full_text.strip():
        raise ValueError("No readable text could be extracted from PDF.")

    return {
        "file_type": "pdf",
        "page_count": page_count,
        "ocr_pages": ocr_pages_count,
        "raw_text": full_text,
    }

def process_image(file_path: str) -> dict:
    """Handles JPG, PNG, TIFF (including multi-frame TIFF)."""
    try:
        img = Image.open(file_path)
        img.verify()  # Check for corruption
        img = Image.open(file_path)  # Reopen after verify
    except Exception as e:
        raise ValueError(f"Corrupted or invalid image file: {str(e)}")

    frame_count = getattr(img, "n_frames", 1)
    texts = []
    for i in range(frame_count):
        if frame_count > 1:
            img.seek(i)
        page_text = run_ocr_on_image(img).strip()
        if page_text:
            texts.append(f"[Image Page {i + 1}]\n{page_text}")

    full_text = "\n\n".join(texts)
    if not full_text.strip():
        raise ValueError("OCR extracted empty text from image.")

    return {
        "file_type": "image",
        "page_count": frame_count,
        "ocr_pages": frame_count,
        "raw_text": full_text,
    }

def process_spreadsheet(file_path: str, ext: str) -> dict:
    """Handles XLSX, XLS (multi-sheet), and CSV files."""
    try:
        if ext == ".csv":
            df = pd.read_csv(file_path)
            sheets = {"Sheet1": df}
        else:
            sheets = pd.read_excel(file_path, sheet_name=None)
    except Exception as e:
        raise ValueError(f"Corrupted or unreadable spreadsheet: {str(e)}")

    if not sheets:
        raise ValueError("Spreadsheet has no sheets.")

    sheet_texts = []
    for sheet_name, df in sheets.items():
        df_clean = df.dropna(how="all").dropna(axis=1, how="all")
        if df_clean.empty:
            continue
        csv_repr = df_clean.to_csv(index=False)
        sheet_texts.append(f"=== Sheet: {sheet_name} ===\n{csv_repr}")

    full_text = "\n\n".join(sheet_texts)
    if not full_text.strip():
        raise ValueError("Spreadsheet contains no non-empty data.")

    return {
        "file_type": "csv" if ext == ".csv" else "excel",
        "page_count": len(sheets),
        "ocr_pages": 0,
        "raw_text": full_text,
    }

def parse_document(file_path: str) -> dict:
    if not os.path.exists(file_path) or os.path.getsize(file_path) == 0:
        raise ValueError("File is missing or empty (0 bytes).")

    ext = os.path.splitext(file_path)[1].lower()
    if ext == ".pdf":
        return process_pdf(file_path)
    elif ext in {".jpg", ".jpeg", ".png", ".tiff", ".tif"}:
        return process_image(file_path)
    elif ext in {".xlsx", ".xls", ".csv"}:
        return process_spreadsheet(file_path, ext)
    else:
        raise ValueError(f"Unsupported file format: {ext}")