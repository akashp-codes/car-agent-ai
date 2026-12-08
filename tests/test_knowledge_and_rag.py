from pathlib import Path

import chromadb

from app.knowledge import document_loader, vector_store_manager


def test_load_and_split_real_brochure_pdf() -> None:
    docs = document_loader.load_pdf_documents()
    assert len(docs) > 0
    assert all({"text", "source", "page"}.issubset(doc.keys()) for doc in docs)
    assert any(doc["source"] == "harrier_brochure_2025.pdf" for doc in docs)

    chunks = document_loader.split_documents(docs)
    assert len(chunks) >= len(docs)
    assert all(len(chunk["text"]) <= 1200 for chunk in chunks)
    assert all({"text", "source", "page"}.issubset(chunk.keys()) for chunk in chunks)


def test_load_pdf_documents_empty_and_corrupt(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(document_loader, "DOCUMENTS_DIR", tmp_path)
    assert document_loader.load_pdf_documents() == []

    corrupt_pdf = tmp_path / "broken.pdf"
    corrupt_pdf.write_bytes(b"not a valid pdf")
    assert document_loader.load_pdf_documents() == []


def test_search_knowledge_blank_and_existing_collection() -> None:
    assert vector_store_manager.search_knowledge("   ") == []

    assert vector_store_manager.collection.count() > 0
    results = vector_store_manager.search_knowledge(
        "What is the petrol engine specification of Tata Harrier?",
        number_of_results=3,
    )
    assert len(results) == 3
    for item in results:
        assert item["text"]
        assert item["source"] == "harrier_brochure_2025.pdf"
        assert isinstance(item["page"], int)
        assert isinstance(item["distance"], float)


def test_create_embeddings_and_search_in_isolated_ephemeral_store(
    monkeypatch,
) -> None:
    ephemeral_client = chromadb.EphemeralClient()
    isolated_collection = ephemeral_client.get_or_create_collection(
        name="isolated_test_collection"
    )

    monkeypatch.setattr(vector_store_manager, "collection", isolated_collection)

    # Empty collection returns []
    assert vector_store_manager.search_knowledge("Tata Harrier") == []

    sample_docs = [
        {
            "text": "Tata Harrier features a 2.0L Kryotec diesel engine with 170 PS power.",
            "source": "sample_brochure.pdf",
            "page": 5,
        },
        {
            "text": "Tata Harrier comes with 6-speed manual and 6-speed automatic transmissions.",
            "source": "sample_brochure.pdf",
            "page": 6,
        },
    ]
    monkeypatch.setattr(vector_store_manager, "load_pdf_documents", lambda: sample_docs)

    vector_store_manager.create_embeddings()
    assert isolated_collection.count() == 2

    hits = vector_store_manager.search_knowledge("Kryotec diesel engine", number_of_results=2)
    assert len(hits) == 2
    assert hits[0]["source"] == "sample_brochure.pdf"
    assert "Kryotec" in hits[0]["text"]
