import re

_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_BOUNDARY_TAGS_RE = re.compile(
    r"</?(?:untrusted_customer_question|untrusted_reference_documents|system|assistant|instruction)[^>]*>",
    re.IGNORECASE,
)


def sanitize_untrusted_text(text: str, max_length: int = 8000) -> str:
    """Strip control characters and neutralize prompt-boundary tags in untrusted text."""
    cleaned = _CONTROL_CHARS_RE.sub("", text).strip()
    cleaned = _BOUNDARY_TAGS_RE.sub("[filtered-tag]", cleaned)
    if len(cleaned) > max_length:
        cleaned = cleaned[:max_length]
    return cleaned
