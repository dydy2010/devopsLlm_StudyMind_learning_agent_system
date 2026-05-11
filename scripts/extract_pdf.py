"""Reusable PDF text extractor. Usage: python3 scripts/extract_pdf.py <path> [output.md]"""

import sys
from pathlib import Path

try:
    from pypdf import PdfReader
except ImportError:
    print("pypdf not installed. Run: pip install pypdf")
    sys.exit(1)


def extract(pdf_path: str, output_path: str | None = None) -> str:
    reader = PdfReader(pdf_path)
    text_parts = []
    for i, page in enumerate(reader.pages):
        text = page.extract_text() or ""
        text_parts.append(f"--- Page {i + 1} ---\n{text}")
    full_text = "\n\n".join(text_parts)
    if output_path:
        Path(output_path).write_text(full_text, encoding="utf-8")
        print(f"Extracted {len(reader.pages)} pages → {output_path}")
    else:
        print(full_text)
    return full_text


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(f"Usage: {sys.argv[0]} <pdf_path> [output.md]")
        sys.exit(1)
    extract(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None)
