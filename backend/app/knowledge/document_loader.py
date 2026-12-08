
import logging
from pathlib import Path
import pymupdf

from langchain_text_splitters import RecursiveCharacterTextSplitter

logger = logging.getLogger(__name__)

# Locate the documents folder
KNOWLEDGE_DIR = Path(__file__).resolve().parent
DOCUMENTS_DIR = KNOWLEDGE_DIR / "documents"

MAX_PDF_FILE_SIZE_BYTES = 50 * 1024 * 1024  # 50 MB per PDF
MAX_PDF_PAGES = 500
MAX_PAGE_TEXT_CHARS = 50_000


def load_pdf_documents():
    """Read all PDF files from the documents folder within safe size and page bounds."""

    documents = []

    base_dir = DOCUMENTS_DIR.resolve()
    pdf_files = sorted(DOCUMENTS_DIR.glob("*.pdf"))

    if not pdf_files:
        logger.info("No PDF documents found in documents directory.")
        return documents

    for pdf_path in pdf_files:
        if pdf_path.is_symlink():
            logger.warning("Skipping symlinked PDF path: %s", pdf_path.name)
            continue

        resolved_path = pdf_path.resolve()
        if not resolved_path.is_relative_to(base_dir):
            logger.warning("Skipping PDF outside documents directory: %s", pdf_path.name)
            continue

        file_size = resolved_path.stat().st_size
        if file_size > MAX_PDF_FILE_SIZE_BYTES:
            logger.warning(
                "Skipping oversized PDF %s (%d bytes exceeds limit).",
                pdf_path.name,
                file_size,
            )
            continue

        logger.info("Reading PDF: %s", pdf_path.name)
        pdf = None
        try:
            pdf = pymupdf.open(resolved_path)

            if len(pdf) > MAX_PDF_PAGES:
                logger.warning(
                    "PDF %s has %d pages; truncating to %d pages.",
                    pdf_path.name,
                    len(pdf),
                    MAX_PDF_PAGES,
                )

            for page_number, page in enumerate(pdf, start=1):
                if page_number > MAX_PDF_PAGES:
                    break
                text = page.get_text()[:MAX_PAGE_TEXT_CHARS]

                if text.strip():
                    documents.append({
                        "text": text,
                        "source": pdf_path.name,
                        "page": page_number
                    })

        except Exception as error:
            logger.error("Error reading %s: %s", pdf_path.name, error.__class__.__name__)
        finally:
            if pdf is not None:
                pdf.close()

    return documents


def split_documents(documents):
    """Split document text into meaningful chunks."""

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=1200,
        chunk_overlap=250,
        separators=["\n\n", "\n", ". ", " ", ""]
    )

    chunks = []

    for document in documents:
        split_texts = splitter.split_text(document["text"])

        for chunk in split_texts:
            chunks.append({
                "text": chunk,
                "source": document["source"],
                "page": document["page"]
            })

    return chunks