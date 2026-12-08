
from app.knowledge.document_loader import (
    load_pdf_documents,
    split_documents
)

print("\n--- Testing PDF Document Loader ---")

documents = load_pdf_documents()

print("PDF pages loaded:", len(documents))

chunks = split_documents(documents)

print("Text chunks created:", len(chunks))

if chunks:
    print("\nFirst chunk:")
    print(chunks[0]["text"][:300])

print("\nDocument loader test completed!")
