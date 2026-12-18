import logging
from pathlib import Path

import pdfplumber

# pdfminer logs a warning for every malformed font descriptor; statements are full of them.
logging.getLogger("pdfminer").setLevel(logging.ERROR)


def pdf_text(path: Path) -> str:
    with pdfplumber.open(path) as pdf:
        return "\n".join(page.extract_text() or "" for page in pdf.pages)
