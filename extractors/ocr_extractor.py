"""OCR for scanned PDF pages: OpenCV preprocessing + Tesseract (or PaddleOCR)."""
from __future__ import annotations

import logging

import numpy as np

from config.settings import get_settings

log = logging.getLogger(__name__)
# Tesseract language packs for Indian scripts (install the matching tesseract-ocr-* packages)
TESS_LANGS = "eng+hin"


def preprocess(img: np.ndarray) -> np.ndarray:
    """Grayscale, denoise, deskew and binarise a page image (uint8)."""
    import cv2
    gray = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY) if img.ndim == 3 else img
    gray = cv2.fastNlMeansDenoising(gray, h=15)
    th = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 31, 15)
    coords = np.column_stack(np.where(th < 128))
    if len(coords) > 200:
        angle = cv2.minAreaRect(coords.astype(np.float32))[-1]
        angle = -(90 + angle) if angle < -45 else -angle
        if 0.3 < abs(angle) < 15:
            h, w = th.shape
            M = cv2.getRotationMatrix2D((w // 2, h // 2), angle, 1.0)
            th = cv2.warpAffine(th, M, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
    return th


def _tesseract_langs() -> str:
    try:
        import pytesseract
        available = set(pytesseract.get_languages(config=""))
        langs = [l for l in TESS_LANGS.split("+") if l in available]
        return "+".join(langs) or "eng"
    except Exception:
        return "eng"


def ocr_image(img: np.ndarray) -> tuple[str, float]:
    """Return (text, mean confidence 0-1)."""
    engine = get_settings().ocr_engine
    pre = preprocess(img)
    if engine == "paddle":
        try:
            from paddleocr import PaddleOCR  # optional heavy dependency
            ocr = PaddleOCR(use_angle_cls=True, lang="en", show_log=False)
            res = ocr.ocr(pre, cls=True)
            lines = [(l[1][0], l[1][1]) for page in res or [] for l in page or []]
            if lines:
                return "\n".join(t for t, _ in lines), float(np.mean([c for _, c in lines]))
        except Exception as e:  # fall through to tesseract
            log.warning("PaddleOCR failed (%s); falling back to Tesseract", e)
    if engine == "none":
        return "", 0.0
    import pytesseract
    data = pytesseract.image_to_data(pre, lang=_tesseract_langs(), output_type=pytesseract.Output.DICT)
    words = [(w, float(c)) for w, c in zip(data["text"], data["conf"]) if w.strip() and float(c) >= 0]
    text = pytesseract.image_to_string(pre, lang=_tesseract_langs())
    conf = float(np.mean([c for _, c in words])) / 100 if words else 0.0
    return text, conf


def ocr_pdf_page(page, zoom: float = 2.5) -> tuple[str, float]:
    """OCR a PyMuPDF page object."""
    import fitz
    pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom))
    img = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)
    if pix.n == 4:
        img = img[:, :, :3]
    return ocr_image(img)
