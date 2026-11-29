"""OCR des documents scannés (Tesseract, retenu au benchmark)."""
from __future__ import annotations

import os
from pathlib import Path

import pymupdf
import pytesseract
from PIL import Image

TESSERACT_CMD = os.environ.get("TESSERACT_CMD", r"C:\Program Files\Tesseract-OCR\tesseract.exe")
TESSDATA_DIR = Path(os.environ.get("TESSDATA_DIR", "data/tessdata"))
LANGUE_OCR = "fra"
DPI_OCR = 300


def ocr_pdf(chemin_pdf, dossier) -> list[tuple[int, str, Path]]:
    """Rend chaque page en PNG (300 dpi) puis lit son texte.

    Renvoie [(numéro de page, texte, fichier image de la page)].
    """
    pytesseract.pytesseract.tesseract_cmd = TESSERACT_CMD
    os.environ["TESSDATA_PREFIX"] = str(TESSDATA_DIR.resolve())

    dossier = Path(dossier)
    sorties = []
    with pymupdf.open(chemin_pdf) as pdf:
        for num, page in enumerate(pdf, start=1):
            fichier = dossier / f"page_{num:03d}_scan.png"
            page.get_pixmap(dpi=DPI_OCR).save(fichier)
            with Image.open(fichier) as img:
                texte = pytesseract.image_to_string(img, lang=LANGUE_OCR).strip()
            sorties.append((num, texte, fichier))
    return sorties