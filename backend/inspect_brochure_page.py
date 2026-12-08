
import pymupdf
from pathlib import Path

pdf_path = (
    Path(__file__).resolve().parent
    / "app"
    / "knowledge"
    / "documents"
    / "harrier_brochure_2025.pdf"
)

pdf = pymupdf.open(pdf_path)

# Page 20 (Python uses zero-based page indexing)
page = pdf[19]

print("\n========== COMPLETE PAGE 20 TEXT ==========\n")
print(page.get_text())

pdf.close()

