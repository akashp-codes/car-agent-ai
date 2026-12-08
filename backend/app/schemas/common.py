from datetime import date
import re

PHONE_PATTERN = re.compile(r"^\+?[0-9]{10,15}$")


def validate_non_empty_text(value: str, field_name: str = "field") -> str:
    """Strip whitespace, reject NUL bytes, and ensure a string field is not blank."""
    if "\x00" in value:
        raise ValueError(f"{field_name} contains invalid NUL characters")
    cleaned = value.strip()
    if not cleaned:
        raise ValueError(f"{field_name} cannot be blank")
    return cleaned


def validate_phone_number(value: str) -> str:
    """Normalize formatting separators and validate a 10-15 digit phone number."""
    cleaned = re.sub(r"[\s\-()]+", "", value.strip())
    if not PHONE_PATTERN.fullmatch(cleaned):
        raise ValueError(
            "Phone number must contain 10 to 15 digits and may optionally start with '+'."
        )
    return cleaned


def validate_future_or_today_date(value: date) -> date:
    """Ensure booking dates are not in the past."""
    if value < date.today():
        raise ValueError("Preferred date cannot be in the past.")
    return value
