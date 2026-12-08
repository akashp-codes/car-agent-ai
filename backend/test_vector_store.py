
from app.knowledge.vector_store_manager import (
    search_knowledge,
    collection
)

print("\n========== CHROMADB TEST ==========")

# Step 1: Check stored chunks
print("\nTotal chunks in ChromaDB:", collection.count())

# Step 2: Search the knowledge base
question = "What is the petrol engine name and specification in the Tata Harrier?"

print("\nCustomer question:", question)

results = search_knowledge(question, number_of_results=5)

print("\nRelevant information found:")

if not results:
    print("No relevant information found.")
else:
    for index, result in enumerate(results, start=1):
        print(f"\nResult {index}:")
        print("Source:", result["source"])
        print("Page:", result["page"])
        print("Distance:", round(result["distance"], 4))
        print("Complete Content:")
        print(result["text"])
        print("-" * 60)

print("\n========== TEST COMPLETED ==========")

from app.knowledge.vector_store_manager import (
    search_knowledge,
    collection
)

print("\n========== CHROMADB TEST ==========")

# Step 1: Check stored chunks
print("\nTotal chunks in ChromaDB:", collection.count())

# Step 2: Search the knowledge base
question = "What is the petrol engine name and specification in the Tata Harrier?"

print("\nCustomer question:", question)

results = search_knowledge(question, number_of_results=5)

print("\nRelevant information found:")

if not results:
    print("No relevant information found.")
else:
    for index, result in enumerate(results, start=1):
        print(f"\nResult {index}:")
        print("Source:", result["source"])
        print("Page:", result["page"])
        print("Distance:", round(result["distance"], 4))
        print("Complete Content:")
        print(result["text"])
        print("-" * 60)

print("\n========== TEST COMPLETED ==========")
