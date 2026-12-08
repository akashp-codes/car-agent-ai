
from typing import TypedDict
from langgraph.graph import StateGraph, END


class SupervisorState(TypedDict):
    question: str
    selected_agent: str
    reason: str


def classify_question(state: SupervisorState) -> SupervisorState:

    question = state["question"].lower().strip()

    # Service-related questions and vehicle safety issues
    service_keywords = [
        "service", "maintenance", "repair",
        "problem", "issue", "complaint",
        "appointment", "warning light",
        "breakdown", "customer support",
        "overheat", "overheating",
        "engine hot", "temperature high",
        "smoke", "fuel leak",
        "brake", "brakes", "steering",
        "not starting", "engine problem",
        "flat tyre", "flat tire",
        "roadside assistance",
        "burning smell", "oil leak",
        "battery problem", "puncture"
    ]

    # Explicit sales-related questions
    sales_keywords = [
        "price", "cost", "buy", "purchase",
        "compare", "comparison", "variant",
        "recommend", "emi", "down payment",
        "test drive", "book a car",
        "family car", "budget", "which car",
        "vehicle discovery", "suitable car"
    ]

    # Vehicle knowledge and technical questions
    knowledge_keywords = [
        "specification", "specifications",
        "brochure", "manual", "capacity",
        "horsepower", "torque", "transmission",
        "airbags", "engine", "petrol", "diesel",
        "mileage", "fuel efficiency",
        "features", "technology",
        "what is", "how does", "explain",
        "information", "tell me about"
    ]

    if any(word in question for word in service_keywords):
        selected_agent = "service"
        reason = "Vehicle service, maintenance or safety-related question."

    elif any(word in question for word in sales_keywords):
        selected_agent = "sales"
        reason = "Vehicle sales, pricing or comparison question."

    elif any(word in question for word in knowledge_keywords):
        selected_agent = "knowledge"
        reason = "Vehicle technical information or documentation question."

    else:
        selected_agent = "sales"
        reason = "General vehicle discovery or buying assistance."

    return {
        "question": state["question"],
        "selected_agent": selected_agent,
        "reason": reason
    }


def build_supervisor_graph():

    workflow = StateGraph(SupervisorState)

    workflow.add_node("supervisor", classify_question)
    workflow.set_entry_point("supervisor")
    workflow.add_edge("supervisor", END)

    return workflow.compile()


supervisor_agent = build_supervisor_graph()


if __name__ == "__main__":

    test_questions = [
        "What is the price of Tata Harrier?",
        "I want to book a vehicle service appointment.",
        "What is the petrol engine specification of Tata Harrier?",
        "Compare Tata Harrier variants.",
        "My car is overheating. What should I do?",
        "My brakes are not working properly.",
        "There is smoke coming from my car.",
        "My steering is not working properly.",
        "What is the torque of the diesel engine?",
        "My car has an oil leak."
    ]

    print("\n========== SUPERVISOR AGENT TEST ==========")

    for question in test_questions:

        result = supervisor_agent.invoke({
            "question": question,
            "selected_agent": "",
            "reason": ""
        })

        print("\nCustomer:", result["question"])
        print("Selected Agent:", result["selected_agent"])
        print("Reason:", result["reason"])

    print("\n========== TEST COMPLETED ==========")
