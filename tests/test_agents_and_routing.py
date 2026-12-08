from app.agents import llm_client, rag_agent
from app.agents.sales import sales_agent as sales_module
from app.agents.service import service_agent as service_module
from app.agents.supervisor.supervisor_agent import supervisor_agent


def test_supervisor_routing_categories() -> None:
    cases = [
        ("My car is overheating. What should I do?", "service"),
        ("My brakes are not working properly.", "service"),
        ("I want to book a vehicle service appointment.", "service"),
        ("What is the price of Tata Harrier?", "sales"),
        ("Compare Tata Harrier variants.", "sales"),
        ("What is the petrol engine specification of Tata Harrier?", "knowledge"),
        ("What is the torque of the diesel engine?", "knowledge"),
        ("Which transmission options are available?", "knowledge"),
        ("Hello there", "sales"),
    ]
    for question, expected_agent in cases:
        result = supervisor_agent.invoke(
            {"question": question, "selected_agent": "", "reason": ""}
        )
        assert result["selected_agent"] == expected_agent
        assert result["reason"]


def test_sales_agent_empty_and_mocked_response(monkeypatch) -> None:
    empty_res = sales_module.sales_agent.invoke({"question": "   ", "answer": ""})
    assert "please enter your vehicle-related question" in empty_res["answer"].lower()

    captured = {}

    def fake_generate(prompt: str) -> str:
        captured["prompt"] = prompt
        return "Tata Harrier is a spacious 5-seater SUV."

    monkeypatch.setattr(sales_module, "generate_response", fake_generate)
    res = sales_module.sales_agent.invoke(
        {"question": "Which Tata SUV fits a family?", "answer": ""}
    )
    assert res["answer"] == "Tata Harrier is a spacious 5-seater SUV."
    assert "Which Tata SUV fits a family?" in captured["prompt"]


def test_service_agent_empty_and_mocked_response(monkeypatch) -> None:
    empty_res = service_module.service_agent.invoke({"question": "  ", "answer": ""})
    assert "please describe your vehicle service requirement" in empty_res["answer"].lower()

    captured = {}

    def fake_generate(prompt: str) -> str:
        captured["prompt"] = prompt
        return "Please stop safely and contact Tata roadside assistance."

    monkeypatch.setattr(service_module, "generate_response", fake_generate)
    res = service_module.service_agent.invoke(
        {"question": "My engine is overheating.", "answer": ""}
    )
    assert res["answer"] == "Please stop safely and contact Tata roadside assistance."
    assert "My engine is overheating." in captured["prompt"]


def test_llm_client_success_and_error_fallback(monkeypatch) -> None:
    monkeypatch.setattr(
        llm_client.ollama,
        "chat",
        lambda model, messages: {"message": {"content": "Mocked Ollama output"}},
    )
    assert llm_client.generate_response("Hi") == "Mocked Ollama output"

    def broken_chat(**_kwargs):
        raise ConnectionError("Ollama service not running")

    monkeypatch.setattr(llm_client.ollama, "chat", broken_chat)
    assert (
        llm_client.generate_response("Hi")
        == "Sorry, I am unable to generate a response right now."
    )


def test_rag_agent_empty_no_docs_and_grounded_answer(monkeypatch) -> None:
    blank = rag_agent.generate_rag_answer("   ")
    assert blank == {"answer": "Please enter a question.", "sources": []}

    monkeypatch.setattr(rag_agent, "search_knowledge", lambda q, number_of_results=5: [])
    no_docs = rag_agent.generate_rag_answer("Unknown car spec")
    assert "couldn't find relevant information" in no_docs["answer"].lower()
    assert no_docs["sources"] == []

    monkeypatch.setattr(
        rag_agent,
        "search_knowledge",
        lambda q, number_of_results=5: [
            {
                "text": "1.5L HYPERION GDI Petrol Engine producing 170 PS.",
                "source": "harrier_brochure_2025.pdf",
                "page": 20,
                "distance": 0.25,
            }
        ],
    )
    monkeypatch.setattr(
        rag_agent,
        "generate_response",
        lambda prompt: "The Tata Harrier petrol uses the 1.5L HYPERION GDI engine (Page 20).",
    )

    grounded = rag_agent.generate_rag_answer("What is the petrol engine of Tata Harrier?")
    assert "HYPERION" in grounded["answer"]
    assert grounded["sources"] == [{"document": "harrier_brochure_2025.pdf", "page": 20}]
