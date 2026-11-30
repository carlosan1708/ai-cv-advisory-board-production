"""Configuration for the two independently hosted acceptance scenarios."""

import os


def required_settings(*keys: str) -> list[str]:
    values = [os.getenv(key, "").strip() for key in keys]
    missing = [key for key, value in zip(keys, values, strict=True) if not value]
    if missing:
        raise ValueError(f"Missing external E2E configuration: {', '.join(missing)}")
    return values
