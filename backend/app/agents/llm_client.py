
import logging

import ollama

logger = logging.getLogger(__name__)

MODEL_NAME = "llama3.2:3b"


def generate_response(prompt: str, system_prompt: str | None = None) -> str:
    """
    Send a prompt to the local Ollama model
    and return the generated response.
    """
    messages = []
    if system_prompt:
        messages.append({"role": "system", "content": system_prompt})
    messages.append({"role": "user", "content": prompt})

    try:
        response = ollama.chat(
            model=MODEL_NAME,
            messages=messages,
        )

        return response["message"]["content"]

    except Exception as error:
        logger.error("Ollama error: %s", error.__class__.__name__)
        return "Sorry, I am unable to generate a response right now."


def test_ollama():
    """Test the connection to Ollama."""

    prompt = "Explain artificial intelligence in two sentences."

    answer = generate_response(prompt)

    print("\n========== OLLAMA RESPONSE ==========")
    print(answer)
    print("\n========== TEST COMPLETED ==========")


if __name__ == "__main__":
    test_ollama()
