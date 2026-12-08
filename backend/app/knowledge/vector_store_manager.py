
from pathlib import Path

import chromadb
from sentence_transformers import SentenceTransformer

from app.knowledge.document_loader import (
    load_pdf_documents,
    split_documents
)


# Store ChromaDB data inside the project
KNOWLEDGE_DIR = Path(__file__).resolve().parent
VECTOR_STORE_DIR = KNOWLEDGE_DIR / "vector_store"

COLLECTION_NAME = "tata_harrier_knowledge"


# Load the embedding model
print("Loading embedding model...")

embedding_model = SentenceTransformer(
    "sentence-transformers/all-MiniLM-L6-v2"
)


# Create persistent ChromaDB client
chroma_client = chromadb.PersistentClient(
    path=str(VECTOR_STORE_DIR)
)


# Create or reuse collection
collection = chroma_client.get_or_create_collection(
    name=COLLECTION_NAME,
    metadata={"description": "Tata Harrier vehicle knowledge"}
)


def create_embeddings():
    """Load PDFs, create embeddings and store them in ChromaDB."""

    documents = load_pdf_documents()
    chunks = split_documents(documents)

    if not chunks:
        print("No document chunks available.")
        return

    # Remove old chunks before storing updated chunks
    existing_ids = collection.get()["ids"]

    if existing_ids:
        collection.delete(ids=existing_ids)
        print("Old document chunks removed.")

    ids = []
    texts = []
    metadatas = []

    for index, chunk in enumerate(chunks):
        ids.append(f"harrier_chunk_{index}")
        texts.append(chunk["text"])
        metadatas.append({
            "source": chunk["source"],
            "page": chunk["page"]
        })

    print(f"Creating embeddings for {len(texts)} chunks...")

    embeddings = embedding_model.encode(
        texts,
        show_progress_bar=True
    ).tolist()

    collection.upsert(
        ids=ids,
        documents=texts,
        embeddings=embeddings,
        metadatas=metadatas
    )

    print(f"Successfully stored {len(ids)} chunks in ChromaDB.")


def search_knowledge(query: str, number_of_results: int = 3):
    """Find relevant document chunks for a customer question."""

    if not query.strip():
        return []

    total_chunks = collection.count()

    if total_chunks == 0:
        return []

    query_embedding = embedding_model.encode(query).tolist()

    results = collection.query(
        query_embeddings=[query_embedding],
        n_results=min(number_of_results, total_chunks),
        include=["documents", "metadatas", "distances"]
    )

    relevant_results = []

    documents = results.get("documents", [[]])[0]
    metadatas = results.get("metadatas", [[]])[0]
    distances = results.get("distances", [[]])[0]

    for document, metadata, distance in zip(
        documents, metadatas, distances
    ):
        relevant_results.append({
            "text": document,
            "source": metadata.get("source", "Unknown"),
            "page": metadata.get("page", "Unknown"),
            "distance": distance
        })

    return relevant_results
