import logging
from pathlib import Path

import pdfplumber

# pdfminer logs a warning for every malformed font descriptor; statements are full of them.
logging.getLogger("pdfminer").setLevel(logging.ERROR)


def pdf_text(path: Path, x_tolerance: float = 3) -> str:
    """Text of every page.

    x_tolerance: max gap (in points) between letters of one word. Lower it
    for PDFs whose words come out glued together.
    """
    with pdfplumber.open(path) as pdf:
        return "\n".join(page.extract_text(x_tolerance=x_tolerance) or "" for page in pdf.pages)


def pdf_lines(path: Path, x_tolerance: float = 3) -> list[list[dict]]:
    """Per page, each text line as pdfplumber gives it: {'text', 'x0', 'x1', 'top', ...}.

    Use when column position matters, e.g. telling a Credits column from a Charges column.
    """
    with pdfplumber.open(path) as pdf:
        return [page.extract_text_lines(x_tolerance=x_tolerance) for page in pdf.pages]


def pdf_words(path: Path) -> list[list[dict]]:
    """Per page, each word with its position."""
    with pdfplumber.open(path) as pdf:
        return [page.extract_words() for page in pdf.pages]
